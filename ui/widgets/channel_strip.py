from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class ChannelStrip(QWidget):
    """One channel entry in the 60px sidebar: 2px left accent border in the
    channel's identity color (active only), short-name header, live µV
    readout. Plain QWidget rather than QListWidget per SKILL.md, so we get
    full control over the accent paint and two-line label."""

    def __init__(self, short_name: str, full_name: str, color: str, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self._active = True
        self.full_name = full_name
        self.setToolTip(full_name)
        self.setFixedHeight(40)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 6, 6)
        layout.setSpacing(2)

        self.name_label = QLabel(short_name)
        self.name_label.setProperty("role", "channel-header")
        self.value_label = QLabel("--\u00b5V")
        self.value_label.setProperty("role", "data-readout")

        layout.addWidget(self.name_label)
        layout.addWidget(self.value_label)

    def set_value(self, microvolts):
        if microvolts is None:
            self.value_label.setText("\u2014")
        else:
            self.value_label.setText(f"{microvolts:.0f}\u00b5V")

    def set_active(self, active: bool):
        self._active = active
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        # 2px left accent border using this channel's identity color, active only
        if self._active:
            p = QPainter(self)
            p.setPen(Qt.NoPen)
            p.setBrush(self._color)
            p.drawRect(0, 0, 2, self.height())
