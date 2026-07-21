from PySide6.QtWidgets import QPushButton

from ..state import ConnState

STATE_LABELS = {
    ConnState.DISCOVERING: "SCANNING...",
    ConnState.DISCONNECTED: "CONNECT",
    ConnState.CONNECTING: "CONNECTING...",
    ConnState.CONNECTED: "DISCONNECT",
    ConnState.ERROR: "RETRY",
}


class ConnectButton(QPushButton):
    """Single button whose color/text is driven entirely by a dynamic
    'state' property (see theme.py QSS) — never hardcode colors here."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = ConnState.DISCONNECTED
        self.set_state(ConnState.DISCONNECTED)

    def set_state(self, state: ConnState):
        self._state = state
        self.setText(STATE_LABELS[state])
        self.setEnabled(state != ConnState.CONNECTING and state != ConnState.DISCOVERING)
        self.setProperty("state", state.value)
        self.style().unpolish(self)
        self.style().polish(self)
