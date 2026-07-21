/*
 * EMG-SCOPE v3.1 — ESP32 Single-Channel Diagnostic Firmware
 * ---------------------------------------------------------
 * Samples only ONE analog channel (CH1 -> D13) and streams it
 * inside the standard 8-channel packet structure to maintain
 * full host-side compatibility.
 * 
 * Channels 2-8 are hardcoded to 0 to prevent floating-pin
 * crosstalk/bleed-through and noise.
 * 
 * Packet format (standard 23-byte):
 *   [0xAA][0xAA][uint32 timestamp_us][int16 x 8 channels][uint8 checksum]
 */

#include <Arduino.h>
#include <WiFi.h>
#include <esp_adc_cal.h>
#include <esp_bt.h>

// ---------------- Configuration ----------------

constexpr uint8_t  SINGLE_CHANNEL_PIN = 27;      // CH1 - LZM (ADC1)
constexpr uint32_t BAUD_RATE          = 460800;   // 23B x 1kHz = 23kB/s payload
constexpr uint32_t SAMPLE_RATE_HZ     = 1000;      // target 1 kHz per spec
constexpr uint8_t  SYNC_BYTE          = 0xAA;
constexpr uint8_t  OVERSAMPLE_N       = 4;         // reads averaged per sample

constexpr adc_bits_width_t ADC_WIDTH     = ADC_WIDTH_BIT_12; // 0-4095
constexpr adc_atten_t      ADC_ATTEN     = ADC_ATTEN_DB_11;  // ~0-3.3V full-scale
constexpr uint32_t         ADC_VREF_MV   = 1100; // used only as calibration fallback
constexpr int32_t          AD620_BIAS_MV = 1650; // set to your actual AD620 bias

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

hw_timer_t *sampleTimer = nullptr;
volatile bool sampleDue = false;

void IRAM_ATTR onSampleTimer() {
  sampleDue = true;
}

// Static, reused every cycle — no per-sample allocation.
static EMGPacket pkt;
static esp_adc_cal_characteristics_t adcCal;

// ---------------- Helpers ----------------

inline uint8_t computeChecksum(const EMGPacket &p) {
  const uint8_t *bytes = reinterpret_cast<const uint8_t *>(&p);
  uint8_t sum = 0;
  for (size_t i = 2; i < sizeof(EMGPacket) - 1; i++) {
    sum ^= bytes[i];
  }
  return sum;
}

inline int16_t readSingleChannel(uint8_t pin) {
  // Since we only read one channel, we don't have crosstalk settling issues,
  // but we still do one dummy read for safety.
  analogRead(pin); 

  uint32_t acc = 0;
  for (uint8_t i = 0; i < OVERSAMPLE_N; i++) {
    acc += analogRead(pin);
  }
  uint32_t rawAvg = acc / OVERSAMPLE_N;

  // Apply factory calibration
  uint32_t mv = esp_adc_cal_raw_to_voltage(rawAvg, &adcCal);

  return (int16_t)((int32_t)mv - AD620_BIAS_MV);
}

// ---------------- Setup ----------------

void setup() {
  Serial.begin(BAUD_RATE);

  // Disable radios
  WiFi.mode(WIFI_OFF);
  btStop();

  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);

  pinMode(SINGLE_CHANNEL_PIN, INPUT);

  esp_adc_cal_characterize(ADC_UNIT_1, ADC_ATTEN, ADC_WIDTH, ADC_VREF_MV, &adcCal);

  pkt.sync0 = SYNC_BYTE;
  pkt.sync1 = SYNC_BYTE;
  
  // Fill other channels with 0 permanently
  for (uint8_t i = 1; i < 8; i++) {
    pkt.channels[i] = 0;
  }

  // 1 MHz timer tick (1us/tick) -> alarm every SAMPLE period in us.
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

  // Read only the configured single channel (CH1)
  pkt.channels[0] = readSingleChannel(SINGLE_CHANNEL_PIN);

  pkt.checksum = computeChecksum(pkt);

  Serial.write(reinterpret_cast<uint8_t *>(&pkt), sizeof(EMGPacket));
}
