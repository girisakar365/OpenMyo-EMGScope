# OpenMyo — EMGScope

A desktop application for real-time visualization and analysis of 8-channel EMG (electromyography) signals. Built with Python and PySide6, it connects to custom ESP32-based hardware to stream, display, and analyze muscle activity data live.

---

## What is this?

OpenMyo EMGScope is an oscilloscope-style tool designed for EMG research and development. It reads raw muscle-electrical signals from an acquisition device over serial and renders them in real time across multiple visualization modes — from raw waveforms to frequency spectra.

The app includes a built-in signal simulator, so you can explore the full interface and all visualization modes without any hardware attached.

## Key capabilities

- **8-channel live EMG streaming** from a serial-connected ESP32 acquisition board
- **Multiple visualization modes** — Raw waveform, FFT, Power Spectral Density (PSD), Envelope, and Spectrogram
- **Per-channel signal processing** — bandpass filtering, notch filtering, and envelope detection
- **Hardware simulator** — realistic synthetic EMG-like signals for UI testing without a device
- **Automatic port detection** — ranks available serial ports, prioritizing known Arduino/ESP32 boards

## Hardware

The firmware for the ESP32 acquisition board lives in the `firmware/` directory. The board samples up to 8 EMG channels and streams them over serial as comma-separated values at ~1 kHz.

## Getting started

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Run with simulator (no hardware needed)
python main.py

# Run with real hardware
python main.py --hardware
```

## Stack

| Layer | Technology |
|---|---|
| GUI | PySide6 (Qt6) |
| Plotting | PyQtGraph |
| Signal processing | NumPy, SciPy |
| Hardware comms | pyserial |

---

> **License:** MIT
