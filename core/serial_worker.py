"""
core/serial_worker.py — background serial acquisition worker for the
ESP32 EMG-SCOPE firmware.

This is the backend counterpart consumed by `ui/acquisition.py`'s
AcquisitionController (see project_architecture.md §4). It never touches
UI state directly — everything crosses the thread boundary through Qt
signals, per SKILL.md's "Threading note" and the connection state machine
in EMG_SCOPE_v3_Review_and_Spec.md §2.4.

Typical wiring inside ui/acquisition.py:

    from core.serial_worker import SerialAcquisitionWorker, ConnState

    self._worker = SerialAcquisitionWorker(baud=115200)
    self._worker.state_changed.connect(self._on_state_changed)
    self._worker.sample_ready.connect(self._on_sample_ready)
    self._worker.packet_count.connect(app_state.set_packet_count)
    self._worker.error_occurred.connect(self._on_error)
    self._worker.start_acquisition()

    # on user selecting a specific port/baud in the Hardware Config panel:
    self._worker.set_port_and_baud(port, baud)
"""

from __future__ import annotations

import time
from enum import Enum
from typing import List, Optional

import serial
from PySide6.QtCore import QThread, Signal

from core.port_detect import find_best_port
from core.protocol import PACKET_SIZE, SYNC_BYTES, ChecksumError, decode_packet


class ConnState(str, Enum):
    """Mirrors the state machine in EMG_SCOPE_v3_Review_and_Spec.md §2.4."""
    DISCOVERING = "discovering"
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"


class SerialAcquisitionWorker(QThread):
    """
    Opens a serial port, decodes EMG packets, and emits them as Qt signals.
    Runs entirely on its own thread (QThread.run) so a blocking serial
    read never stalls the UI event loop.

    Signals:
        state_changed(str):        one of ConnState.value, for driving the
                                    Hardware Config section + top toolbar
                                    status text.
        sample_ready(int, list):   (timestamp_us, [ch1..ch8] raw int16
                                    values), one emission per decoded
                                    packet — this is what feeds
                                    ui/scope/ring_buffer.py.
        packet_count(int):         running total of good packets, throttled
                                    to avoid flooding the UI thread with
                                    signal emissions.
        error_occurred(str):       human-readable message for the status
                                    bar / error banner (spec §2.6).
    """

    state_changed = Signal(str)
    sample_ready = Signal(int, object)
    packet_count = Signal(int)
    error_occurred = Signal(str)

    RECONNECT_DELAY_S = 5.0     # matches spec §2.6 "auto-retry scan every 5s"
    PACKET_COUNT_EMIT_EVERY = 50  # throttle UI updates, not every single packet

    def __init__(
        self,
        port: Optional[str] = None,
        baud: int = 115200,
        auto_reconnect: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.port = port          # None => auto-detect via core.port_detect
        self.baud = baud
        self.auto_reconnect = auto_reconnect

        self._running = False
        self._packets_received = 0
        self._ser: Optional[serial.Serial] = None

    # ---------------- public control (called from the UI thread) ----------------

    def start_acquisition(self):
        """Begin connecting + streaming. Safe to call once; see stop_acquisition."""
        self._running = True
        self.start()  # QThread.start() -> schedules run() on the worker thread

    def stop_acquisition(self):
        """Stop streaming and release the port. Blocks briefly for a clean exit."""
        self._running = False
        self.wait(2000)
        self._close_port()
        self.state_changed.emit(ConnState.DISCONNECTED.value)

    def set_port_and_baud(self, port: Optional[str], baud: int):
        """
        Update the target port/baud. Takes effect on the next (re)connect
        attempt — call stop_acquisition()/start_acquisition() to apply
        immediately to an already-running worker.
        """
        self.port = port
        self.baud = baud

    @property
    def packets_received(self) -> int:
        return self._packets_received

    # ---------------- QThread entry point ----------------

    def run(self):
        while self._running:
            if not self._open_port():
                if not self.auto_reconnect:
                    return
                time.sleep(self.RECONNECT_DELAY_S)
                continue

            self._read_loop()
            self._close_port()

            if not self._running:
                return
            if not self.auto_reconnect:
                self.state_changed.emit(ConnState.DISCONNECTED.value)
                return

            # Port dropped mid-stream (e.g. USB unplug) — spec §2.6 SerialException row
            self.state_changed.emit(ConnState.DISCOVERING.value)
            time.sleep(self.RECONNECT_DELAY_S)

    # ---------------- internals ----------------

    def _open_port(self) -> bool:
        target_port = self.port or find_best_port()
        if not target_port:
            self.error_occurred.emit("No serial port found — check the cable / port selection.")
            self.state_changed.emit(ConnState.DISCONNECTED.value)
            return False

        self.state_changed.emit(ConnState.CONNECTING.value)
        try:
            self._ser = serial.Serial(target_port, self.baud, timeout=1)
            self._ser.reset_input_buffer()
        except serial.SerialException as exc:
            self.error_occurred.emit(self._friendly_serial_error(exc))
            self.state_changed.emit(ConnState.ERROR.value)
            self._ser = None
            return False

        self.state_changed.emit(ConnState.CONNECTED.value)
        return True

    def _close_port(self):
        if self._ser is not None:
            try:
                self._ser.close()
            except serial.SerialException:
                pass
            self._ser = None

    def _read_loop(self):
        ser = self._ser
        while self._running and ser is not None and ser.is_open:
            try:
                sync0 = ser.read(1)
                if sync0 != SYNC_BYTES[:1]:
                    continue
                sync1 = ser.read(1)
                if sync1 != SYNC_BYTES[1:2]:
                    continue

                packet = sync0 + sync1 + ser.read(PACKET_SIZE - 2)
                if len(packet) != PACKET_SIZE:
                    continue  # read() timed out mid-packet; resync next loop

                timestamp_us, channels = decode_packet(packet)

            except ChecksumError:
                continue  # corrupted packet — resync on the next 0xAA 0xAA
            except serial.SerialException as exc:
                self.error_occurred.emit(self._friendly_serial_error(exc))
                self.state_changed.emit(ConnState.ERROR.value)
                return

            self._packets_received += 1
            self.sample_ready.emit(timestamp_us, channels)
            if self._packets_received % self.PACKET_COUNT_EMIT_EVERY == 0:
                self.packet_count.emit(self._packets_received)

    @staticmethod
    def _friendly_serial_error(exc: serial.SerialException) -> str:
        """Map raw pyserial exceptions onto the error copy from spec §2.6."""
        message = str(exc).lower()
        if "permission" in message or "access is denied" in message or "busy" in message:
            return "Port busy — close other applications using it."
        if "could not open" in message or "no such file" in message:
            return "Device not responding — check the cable connection."
        return f"Serial error: {exc}"
