/*
 * EMG-SCOPE v3.1 — ESP32 8-Channel Acquisition Firmware (v3, software-hardened)
 * ------------------------------------------------------------------------
 * Samples 8 single-ended analog EMG channels and streams them over
 * USB serial as fixed-size binary packets:
 *
 *   [0xAA][0xAA][uint32 timestamp_us][int16 x 8 channels][uint8 checksum]
 *
 * Total packet size = 2 + 4 + 16 + 1 = 23 bytes. Matches core/protocol.py
 * (struct "<I8h") on the host side exactly — do not change one side
 * without the other. Channel order in the packet is ALWAYS CH1..CH8
 * regardless of the internal read order below.
 *
 * CHANGES FROM v2 (this revision — all software-side ADC mitigations):
 *
 *   1. WiFi/BT radios explicitly disabled in setup(). The ESP32 radio
 *      shares silicon with ADC2 (6 of our 8 pins) and injects noise /
 *      can make ADC2 reads fail outright while active. Since this build
 *      is serial-only, there's no reason to leave the radios on.
 *
 *   2. Interleaved ADC1/ADC2 read order. D13/D12/D14/D27/D26/D25 are all
 *      ADC2 (one shared S&H cap); D33/D32 are ADC1 (a separate S&H cap).
 *      Reading ADC2 pins back-to-back is the worst case for mux
 *      bleed-through. CHANNEL_READ_ORDER walks the pins in an order that
 *      alternates ADC units wherever possible (only 2 ADC1 pins exist,
 *      so full alternation isn't possible for all 8, but every ADC2 pin
 *      that can be bracketed by an ADC1 read now is). Results are
 *      written back into pkt.channels[] by original channel index, so
 *      the wire packet order is unaffected by this internal reordering.
 *
 *   3. Two throwaway reads per channel instead of one. On a driven
 *      sensor input one throwaway is usually enough, but floating /
 *      high-impedance sources (bare wire, or an AD620 output through
 *      long leads) settle slower — a second throwaway costs one extra
 *      analogRead() (~10-20us) and further reduces residual bleed from
 *      the previous channel.
 *
 *   4. Oversampling kept at 4x (unchanged) — still comfortably inside
 *      budget at 1 kHz once you add up the timing below.
 *
 *   5. Factory ADC calibration (esp_adc_cal) applied instead of raw
 *      counts. The ESP32 ADC's raw-to-voltage curve is non-linear,
 *      especially near the rails. esp_adc_cal reads the chip's
 *      factory-programmed eFuse calibration data and converts raw
 *      counts to millivolts with that correction built in. Output is
 *      still int16, just in mV instead of raw 12-bit counts, centered
 *      on the expected AD620 DC bias (see AD620_BIAS_MV below — set
 *      this to wherever you're biasing your AD620 output, nominally
 *      half-supply, ~1650mV for a 3.3V rail).
 *
 * Timing budget per 1kHz cycle (8 channels):
 *   8ch x (2 throwaway + 4 oversample) reads x ~10-20us/read (ADC1) to
 *   ~20-30us/read (ADC2, slower) ~= roughly 8 x 6 x ~20us avg
 *   ~= 960us worst case. This is tight against the 1ms period — if you
 *   see missed timer alarms (sampleDue backing up / packets skipping),
 *   drop OVERSAMPLE_N to 2 or THROWAWAY_READS to 1 first.
 *
 * Channel -> pin map (order = CH1..CH8, matches EMG-SCOPE channel IDs):
 *   CH1 LZM -> D13 (ADC2)   CH5 RMA -> D26 (ADC2)
 *   CH2 LMN -> D12 (ADC2)   CH6 RDA -> D25 (ADC2)
 *   CH3 LSM -> D14 (ADC2)   CH7 RZM -> D33 (ADC1)
 *   CH4 LCT -> D27 (ADC2)   CH8 RMP -> D32 (ADC1)
 *
 * NOTE: ADC2 pins are unusable while WiFi is active on stock Arduino-ESP32
 * (a known IDF limitation). We now disable WiFi/BT in setup() specifically
 * so all 8 pins are reliable. If you need WiFi later, the 6 ADC2 channels
 * must move to an external ADC (e.g. ADS1115/ADS1298 over I2C/SPI) —
 * that limitation can't be fixed in software.
 *
 * NOT covered by this firmware revision (hardware-only fixes, still
 * recommended before trusting real EMG data — see prior discussion):
 *   - 100nF bypass caps from each ADC pin to GND (high-freq noise)
 *   - Pull-down resistors on any pin without a driven sensor
 *   - Op-amp voltage-follower buffers between AD620 outputs and ESP32
 *   - Twisted-pair / star-ground wiring
 */

#include <Arduino.h>
#include <WiFi.h>
#include <esp_adc_cal.h>
#include <esp_bt.h>

// ---------------- Configuration ----------------

const uint8_t CHANNEL_PINS[8] = {
  13, // CH1 - LZM  (ADC2)
  12, // CH2 - LMN  (ADC2)
  14, // CH3 - LSM  (ADC2)
  27, // CH4 - LCT  (ADC2)
  26, // CH5 - RMA  (ADC2)
  25, // CH6 - RDA  (ADC2)
  33, // CH7 - RZM  (ADC1)
  32, // CH8 - RMP  (ADC1)
};

// Indices into CHANNEL_PINS (NOT pin numbers), ordered so consecutive
// reads alternate ADC1/ADC2 wherever possible. Only CH7/CH8 (indices
// 6/7) are ADC1, so they're spent bracketing the two most-coupled
// ADC2 neighbors (CH1/CH2, which is exactly the pairing that showed
// visible bleed-through during bench testing).
const uint8_t CHANNEL_READ_ORDER[8] = {
  0, // CH1 - D13 (ADC2)
  6, // CH7 - D33 (ADC1)
  1, // CH2 - D12 (ADC2)
  7, // CH8 - D32 (ADC1)
  2, // CH3 - D14 (ADC2)
  3, // CH4 - D27 (ADC2)
  4, // CH5 - D26 (ADC2)
  5, // CH6 - D25 (ADC2)
};

constexpr uint32_t BAUD_RATE        = 460800;   // 23B x 1kHz = 23kB/s payload;
                                                 // update host baud to match.
constexpr uint32_t SAMPLE_RATE_HZ   = 1000;      // target 1 kHz per spec
constexpr uint8_t  SYNC_BYTE        = 0xAA;
constexpr uint8_t  OVERSAMPLE_N     = 4;         // reads averaged per channel
constexpr uint8_t  THROWAWAY_READS  = 2;         // settling reads discarded
                                                  // before real reads begin

constexpr adc_bits_width_t ADC_WIDTH   = ADC_WIDTH_BIT_12; // 0-4095
constexpr adc_atten_t      ADC_ATTEN   = ADC_ATTEN_DB_11;  // ~0-3.3V full-scale
constexpr uint32_t         ADC_VREF_MV = 1100; // used only as calibration
                                                // fallback if eFuse Vref isn't
                                                // burned on this chip
constexpr int32_t          AD620_BIAS_MV = 1650; // set to your actual AD620
                                                  // DC bias point (nominally
                                                  // half of Vsupply). Output
                                                  // channels are centered
                                                  // around 0 relative to this.

// ---------------- Packet format ----------------

#pragma pack(push, 1)
struct EMGPacket {
  uint8_t  sync0;
  uint8_t  sync1;
  uint32_t timestamp_us;
  int16_t  channels[8];
  uint8_t  checksum;
};
#pragma pack(pop)

static_assert(sizeof(EMGPacket) == 23, "EMGPacket layout changed unexpectedly");

// ---------------- Timer-driven sampling ----------------
// A hardware timer ISR just sets a flag at SAMPLE_RATE_HZ; all the actual
// work (ADC reads + serial write) happens in loop(), never inside the ISR.

hw_timer_t *sampleTimer = nullptr;
volatile bool sampleDue = false;

void IRAM_ATTR onSampleTimer() {
  sampleDue = true;
}

// Static, reused every cycle — no per-sample allocation.
static EMGPacket pkt;

// Factory calibration characteristics, computed once in setup().
static esp_adc_cal_characteristics_t adcCal;

// ---------------- Helpers ----------------

inline uint8_t computeChecksum(const EMGPacket &p) {
  const uint8_t *bytes = reinterpret_cast<const uint8_t *>(&p);
  uint8_t sum = 0;
  // XOR everything after the sync bytes, excluding the checksum byte itself
  for (size_t i = 2; i < sizeof(EMGPacket) - 1; i++) {
    sum ^= bytes[i];
  }
  return sum;
}

// One channel: settle, oversample, calibrate to mV, center on AD620 bias.
inline int16_t readChannel(uint8_t pin) {
  for (uint8_t i = 0; i < THROWAWAY_READS; i++) {
    analogRead(pin);                 // discarded: lets the S&H cap settle
                                      // to *this* pin before real reads
  }

  uint32_t acc = 0;
  for (uint8_t i = 0; i < OVERSAMPLE_N; i++) {
    acc += analogRead(pin);          // 0-4095, 12-bit raw counts
  }
  uint32_t rawAvg = acc / OVERSAMPLE_N;

  // Apply factory calibration curve (corrects ADC non-linearity,
  // especially near 0V/3.3V) instead of a naive linear scale.
  uint32_t mv = esp_adc_cal_raw_to_voltage(rawAvg, &adcCal);

  return (int16_t)((int32_t)mv - AD620_BIAS_MV);
}

// ---------------- Setup ----------------

void setup() {
  Serial.begin(BAUD_RATE);

  // Disable radios: frees up ADC2 (6 of our 8 pins share silicon with
  // WiFi) and removes a source of internal EMI. Serial-only build has
  // no need for either.
  WiFi.mode(WIFI_OFF);
  btStop();

  analogReadResolution(12);        // 0-4095
  analogSetAttenuation(ADC_11db);  // ~0-3.3V full-scale input range

  for (uint8_t i = 0; i < 8; i++) {
    pinMode(CHANNEL_PINS[i], INPUT);
  }

  // Characterize using factory eFuse Vref/two-point data if available,
  // falling back to ADC_VREF_MV as a default estimate otherwise.
  esp_adc_cal_characterize(ADC_UNIT_1, ADC_ATTEN, ADC_WIDTH, ADC_VREF_MV, &adcCal);

  pkt.sync0 = SYNC_BYTE;
  pkt.sync1 = SYNC_BYTE;

  // 1 MHz timer tick (1us/tick) -> alarm every SAMPLE period in us.
  // (esp32 core 3.x timerBegin signature: frequency in Hz)
  sampleTimer = timerBegin(1000000);
  timerAttachInterrupt(sampleTimer, &onSampleTimer);
  timerAlarm(sampleTimer, 1000000UL / SAMPLE_RATE_HZ, true, 0);
}

// ---------------- Main loop ----------------

void loop() {
  if (!sampleDue) {
    return;
  }
  sampleDue = false;

  pkt.timestamp_us = micros();

  // Walk pins in the interleaved ADC1/ADC2 order, but write results back
  // by original channel index so the wire packet stays CH1..CH8.
  for (uint8_t i = 0; i < 8; i++) {
    uint8_t chIdx = CHANNEL_READ_ORDER[i];
    pkt.channels[chIdx] = readChannel(CHANNEL_PINS[chIdx]);
  }

  pkt.checksum = computeChecksum(pkt);

  Serial.write(reinterpret_cast<uint8_t *>(&pkt), sizeof(EMGPacket));
}
