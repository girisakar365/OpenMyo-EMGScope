from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from ..theme import CHANNEL_COLORS, SPACING
from ..widgets import ChannelStrip


class Sidebar(QWidget):
    """Fixed 60px-wide sidebar; stays put while only the scope column
    resizes, per the 'fixed-utility fluid-center' layout model."""

    def __init__(self, app_state, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self.setFixedWidth(SPACING["sidebar_w"])
        self.setProperty("role", "panel")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(0)

        self.strips = {}
        for ch_id, meta in CHANNEL_COLORS.items():
            strip = ChannelStrip(meta["short"], meta["name"], meta["color"])
            self.strips[ch_id] = strip
            layout.addWidget(strip)
            divider = QFrame()
            divider.setProperty("role", "divider")
            divider.setFrameShape(QFrame.HLine)
            layout.addWidget(divider)

        layout.addStretch(1)

        self.app_state.channel_values_changed.connect(self._on_values)
        self.app_state.connection_changed.connect(self._on_connection)

    def _on_values(self, values: dict):
        for ch_id, val in values.items():
            if ch_id in self.strips:
                self.strips[ch_id].set_value(val)

    def _on_connection(self, state, message):
        from ..state import ConnState
        connected = state == ConnState.CONNECTED
        for strip in self.strips.values():
            strip.set_active(connected)
            if not connected:
                strip.set_value(None)
