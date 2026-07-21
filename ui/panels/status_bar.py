from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ..theme import SPACING


def _readout(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setProperty("role", "data-readout")
    return lbl


class ScopeStatusBar(QWidget):
    def __init__(self, app_state, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self.setFixedHeight(SPACING["status_bar_h"])
        self.setProperty("role", "panel")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(20)

        self.file_label = _readout("No file")
        self.buffer_label = _readout("Buffer: 0%")
        self.dropped_label = _readout("Dropped: 0")
        self.fps_label = _readout("60 FPS")

        for w in (self.file_label, self.buffer_label, self.dropped_label):
            layout.addWidget(w)
        layout.addStretch(1)
        layout.addWidget(self.fps_label)

        self.app_state.packet_count_changed.connect(self._on_packets)
        self.app_state.error_count_changed.connect(self._on_errors)

    def _on_packets(self, count: int):
        self.buffer_label.setText(f"Packets: {count:,}")

    def _on_errors(self, count: int):
        self.dropped_label.setText(f"Dropped: {count}")

    def set_file(self, path: str):
        self.file_label.setText(path or "No file")
