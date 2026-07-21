"""
Fixed-size multi-channel ring buffer. All 5 plot modes read from the same
buffer (v3 spec 3.5: "All modes read from the same ring buffer — no data
loss on switch"). Envelope (running EWMA) is pre-computed here on write,
per the spec's performance note, rather than per-paint-call.
"""

import threading
import numpy as np

from core.constants import ADC_VREF, ADC_MAX_VAL


class RingBuffer:
    def __init__(self, channels, capacity: int, fs: float, ewma_time_constant_ms: float = 100.0):
        self.channels = list(channels)
        self.capacity = capacity
        self.fs = fs
        self._data = {ch: np.zeros(capacity, dtype=np.float32) for ch in self.channels}
        self._envelope = {ch: np.zeros(capacity, dtype=np.float32) for ch in self.channels}
        self._timestamps = np.zeros(capacity, dtype=np.float64)  # Parallel timestamp array (in microseconds)
        self._write_idx = 0
        self._filled = 0
        self._lock = threading.Lock()
        
        # The envelope calculation uses an Exponentially Weighted Moving Average (EWMA)
        # with a given time-constant in samples, representing the smoothing window.
        self.ewma_time_constant_samples = max(1, int(ewma_time_constant_ms / 1000.0 * fs))

    def set_rms_window_ms(self, ms: float):
        """Deprecated legacy alias to set the EWMA time constant in milliseconds."""
        self.set_ewma_time_constant_ms(ms)

    def set_ewma_time_constant_ms(self, ms: float):
        """Set the EWMA time constant in milliseconds (defines the smoothing window)."""
        self.ewma_time_constant_samples = max(1, int(ms / 1000.0 * self.fs))

    def push(self, timestamp_us: int, channels: list[int]):
        """channels: list of raw int16 values from the serial port"""
        with self._lock:
            idx = self._write_idx % self.capacity
            
            # Persist timestamp
            self._timestamps[idx] = float(timestamp_us)
            
            # Index of the previous circular slot.
            # Using (idx - 1) % capacity correctly resolves the previous slot,
            # falling back to the last element when idx == 0 (NumPy negative-indexing semantics).
            prev_idx = (idx - 1) % self.capacity
            
            # Vref = 3.3V, bits = 12
            VREF_UV = ADC_VREF * 1e6
            MAX_VAL = float(ADC_MAX_VAL)
            
            for i, ch in enumerate(self.channels):
                if i < len(channels):
                    val_uv = channels[i] * (VREF_UV / MAX_VAL)
                    self._data[ch][idx] = val_uv
                    
                    # running EWMA envelope (exponentially weighted moving average)
                    w = self.ewma_time_constant_samples
                    prev_env = self._envelope[ch][prev_idx]
                    alpha = 1.0 / w
                    self._envelope[ch][idx] = np.sqrt(max(0.0, (1 - alpha) * prev_env ** 2 + alpha * val_uv ** 2))
                else:
                    # Missing-channel handling: hold the last written value for both data and envelope
                    # instead of writing 0.0, to prevent downstream scope_widget changes.
                    if self._filled > 0:
                        self._data[ch][idx] = self._data[ch][prev_idx]
                        self._envelope[ch][idx] = self._envelope[ch][prev_idx]
                    else:
                        self._data[ch][idx] = 0.0
                        self._envelope[ch][idx] = 0.0
            self._write_idx += 1
            self._filled = min(self._filled + 1, self.capacity)

    def latest(self, n: int, channel: str) -> np.ndarray:
        """Return the most recent n samples for a channel, oldest-first."""
        with self._lock:
            n = min(n, self._filled)
            if n <= 0:
                return np.array([], dtype=np.float32)
            idx = self._write_idx % self.capacity
            if n <= idx:
                return self._data[channel][idx - n:idx]
            # wraps around the buffer
            return np.concatenate((self._data[channel][idx - n:], self._data[channel][:idx]))

    def latest_envelope(self, n: int, channel: str) -> np.ndarray:
        with self._lock:
            n = min(n, self._filled)
            if n <= 0:
                return np.array([], dtype=np.float32)
            idx = self._write_idx % self.capacity
            if n <= idx:
                return self._envelope[channel][idx - n:idx]
            return np.concatenate((self._envelope[channel][idx - n:], self._envelope[channel][:idx]))

    def time_axis(self, n: int) -> np.ndarray:
        with self._lock:
            n = min(n, self._filled)
            return np.arange(-n, 0) / self.fs

    def time_domain_window(self, n: int, channel: str, envelope: bool = False):
        """
        Return a time-axis/sample pair from one coherent snapshot.
        
        This is the ONLY sanctioned method for retrieving a coherent, lock-consistent
        (t, y) pair. The methods latest(), latest_envelope(), and time_axis() should
        be treated as independent single-value accessors, and not zipped together
        across separate calls.
        """
        with self._lock:
            n = min(n, self._filled)
            if n <= 0:
                return np.array([], dtype=np.float64), np.array([], dtype=np.float32)
            idx = self._write_idx % self.capacity
            t = np.arange(-n, 0) / self.fs
            source = self._envelope if envelope else self._data
            if n <= idx:
                y = source[channel][idx - n:idx]
            else:
                y = np.concatenate((source[channel][idx - n:], source[channel][:idx]))
            return t, y

    def latest_value(self, channel: str):
        with self._lock:
            if self._filled == 0:
                return None
            idx = (self._write_idx - 1) % self.capacity
            return float(self._data[channel][idx])
