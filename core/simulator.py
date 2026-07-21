"""
core/simulator.py - Synthetic EMG generator that mocks the hardware.
Exposes the exact same Qt signal surface as SerialAcquisitionWorker.
"""

import random
import time
import numpy as np
from PySide6.QtCore import QThread, Signal
from core.serial_worker import ConnState

class SimulatedAcquisitionWorker(QThread):
    state_changed = Signal(str)
    sample_ready = Signal(int, object)
    packet_count = Signal(int)
    error_occurred = Signal(str)
    
    PACKET_COUNT_EMIT_EVERY = 50

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = False
        self._packets_emitted = 0
        self._t = 0.0
        self.fs = 1000.0  # ~1kHz emission rate
        self._burst_phase = [random.uniform(0, 10) for _ in range(8)]

    def start_acquisition(self):
        self._running = True
        self.start()

    def stop_acquisition(self):
        self._running = False
        self.wait(2000)
        self.state_changed.emit(ConnState.DISCONNECTED.value)

    def run(self):
        self.state_changed.emit(ConnState.CONNECTING.value)
        time.sleep(0.5)
        self.state_changed.emit(ConnState.CONNECTED.value)
        
        dt = 1.0 / self.fs
        
        while self._running:
            self._t += dt
            channels = []
            for ch in range(8):
                # Generates synthetic data around 2048 baseline.
                # Vref=3.3V, bits=12. 1 bit ~ 0.8uV
                # We simulate in raw units directly.
                raw_noise = np.random.normal(0, 4)
                raw_burst = 50 * max(0, np.sin(self._t * 0.6 + self._burst_phase[ch])) ** 6
                raw = int(raw_noise + raw_burst)
                raw = max(-2048, min(2047, raw))
                channels.append(raw)
            
            timestamp_us = int(self._t * 1e6)
            self.sample_ready.emit(timestamp_us, channels)
            
            self._packets_emitted += 1
            if self._packets_emitted % self.PACKET_COUNT_EMIT_EVERY == 0:
                self.packet_count.emit(self._packets_emitted)
                
            time.sleep(dt)
