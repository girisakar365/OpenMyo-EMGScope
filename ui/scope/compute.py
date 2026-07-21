"""
Frequency-domain compute for FFT / PSD / Spectrogram modes (v3 spec Part 3.3).
Run on a slow QTimer (10 Hz for FFT/PSD, 5 Hz for spectrogram) — never on the
60 FPS raw redraw path.
"""

import numpy as np
from scipy.signal import spectrogram as scipy_spectrogram
from scipy.signal import welch


def compute_fft(window: np.ndarray, fs: float):
    freqs = np.fft.rfftfreq(len(window), d=1 / fs)
    mag = np.abs(np.fft.rfft(window))
    return freqs, mag


def compute_psd(window: np.ndarray, fs: float, nperseg: int = 256):
    nperseg = min(nperseg, len(window))
    freqs, power = welch(window, fs=fs, nperseg=nperseg, noverlap=nperseg // 2, window="hann")
    return freqs, power


def compute_spectrogram(window: np.ndarray, fs: float, nperseg: int = 256):
    nperseg = min(nperseg, len(window))
    f, t, Sxx = scipy_spectrogram(window, fs=fs, nperseg=nperseg, noverlap=nperseg // 2)
    return f, t, 10 * np.log10(Sxx + 1e-12)


SPECTROGRAM_COLORMAP_STOPS = [0.0, 0.15, 0.35, 0.60, 0.85, 1.0]
SPECTROGRAM_COLORMAP_COLORS = [
    (19, 26, 38),
    (0, 100, 120),
    (0, 212, 170),
    (255, 202, 100),
    (255, 107, 53),
    (255, 255, 255),
]
