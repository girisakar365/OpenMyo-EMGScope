from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from ..state import ConnState
from ..theme import SPACING
from ..widgets import StatusDot

STATUS_TEXT = {
    ConnState.DISCOVERING: "SCANNING...",
    ConnState.DISCONNECTED: "DISCONNECTED",
    ConnState.CONNECTING: "CONNECTING...",
    ConnState.CONNECTED: "CONNECTED",
    ConnState.ERROR: "ERROR",
}
STATUS_COLOR = {
    ConnState.DISCOVERING: "#ffcf90",
    ConnState.DISCONNECTED: "#555570",
    ConnState.CONNECTING: "#ffcf90",
    ConnState.CONNECTED: "#46f1c5",
    ConnState.ERROR: "#ffb4ab",
}


class GlobalToolbar(QWidget):
    def __init__(self, app_state, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self.setFixedHeight(SPACING["toolbar_h"])

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(12)

        logo = QLabel("EMG-SCOPE")
        logo.setProperty("role", "brand-logo")
        layout.addWidget(logo)

        subtitle = QLabel("SSI \u2014 Surface EMG Signal Intelligence")
        subtitle.setProperty("role", "caption-small")
        subtitle.setStyleSheet("color: #555570; font-size: 8px;")
        layout.addWidget(subtitle)

        layout.addStretch(1)

        self.status_dot = StatusDot(color=STATUS_COLOR[ConnState.DISCOVERING])
        self.status_label = QLabel(STATUS_TEXT[ConnState.DISCOVERING])
        self.status_label.setProperty("role", "toolbar-item")
        layout.addWidget(self.status_dot)
        layout.addWidget(self.status_label)

        settings_btn = QPushButton("\u2699")
        settings_btn.setFixedWidth(28)
        settings_btn.setToolTip("Settings")
        layout.addWidget(settings_btn)

        self.app_state.connection_changed.connect(self._on_connection_changed)

    def _on_connection_changed(self, state: ConnState, message: str):
        self.status_label.setText(STATUS_TEXT[state])
        self.status_dot.set_color(STATUS_COLOR[state])
        if state in (ConnState.CONNECTING, ConnState.DISCOVERING):
            self.status_dot.start_pulse()
        else:
            self.status_dot.stop_pulse()
