"""
Single source of truth for connection + recording state (v3 spec, Part 2.4 / Part 6).

Widgets subscribe to AppState's signals and update a Qt dynamic property
("state") rather than switching stylesheets directly in Python. QSS in
theme.py is keyed off that property.
"""

from enum import Enum

from PySide6.QtCore import QObject, Signal


class ConnState(str, Enum):
    DISCOVERING = "discovering"
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    ERROR = "error"


class AppState(QObject):
    """Emits signals whenever shared app state changes; nothing else should
    mutate widgets directly — go through here so state stays consistent."""

    connection_changed = Signal(ConnState, str)  # state, message
    recording_changed = Signal(bool)
    plot_mode_changed = Signal(str)
    packet_count_changed = Signal(int)
    error_count_changed = Signal(int)
    channel_values_changed = Signal(dict)  # {"CH1": microvolts, ...}
    channel_quality_changed = Signal(dict)  # {"CH1": 0.0-1.0, ...}

    def __init__(self):
        super().__init__()
        self.conn_state = ConnState.DISCOVERING
        self.recording = False
        self.plot_mode = "raw"
        self.packet_count = 0
        self.error_count = 0
        self.port = None
        self.baud = 115200
        self.last_error = None

    def set_conn_state(self, state: str):
        try:
            enum_state = ConnState(state)
            if enum_state == ConnState.ERROR:
                self.set_connection(enum_state, self.last_error or "")
            else:
                self.set_connection(enum_state)
        except ValueError:
            pass

    def set_packet_count(self, count: int):
        self.packet_count = count
        self.packet_count_changed.emit(self.packet_count)

    def report_error(self, message: str):
        self.last_error = message
        self.bump_errors(1)
        self.set_connection(ConnState.ERROR, message)

    def set_connection(self, state: ConnState, message: str = ""):
        self.conn_state = state
        if state == ConnState.CONNECTED:
            self.last_error = None
        self.connection_changed.emit(state, message)

    def set_recording(self, recording: bool):
        self.recording = recording
        self.recording_changed.emit(recording)

    def set_plot_mode(self, mode: str):
        self.plot_mode = mode
        self.plot_mode_changed.emit(mode)

    def bump_packets(self, n: int = 1):
        self.packet_count += n
        self.packet_count_changed.emit(self.packet_count)

    def bump_errors(self, n: int = 1):
        self.error_count += n
        self.error_count_changed.emit(self.error_count)
