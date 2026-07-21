from PySide6.QtCore import Qt, QPropertyAnimation, Property
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import QWidget


class StatusDot(QWidget):
    """6px circular status indicator. Supports a pulsing opacity animation
    for active-recording / scanning states (DESIGN.md: opacity 1.0 -> 0.4)."""

    def __init__(self, color="#46f1c5", diameter=6, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self._opacity = 1.0
        self._anim = None
        self.setFixedSize(diameter, diameter)

    def get_opacity(self):
        return self._opacity

    def set_opacity(self, value):
        self._opacity = value
        self.update()

    opacity = Property(float, get_opacity, set_opacity)

    def set_color(self, color: str):
        self.stop_pulse()
        self._color = QColor(color)
        self._opacity = 1.0
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor(self._color)
        c.setAlphaF(self._opacity)
        p.setBrush(c)
        p.setPen(Qt.NoPen)
        p.drawEllipse(self.rect())

    def start_pulse(self):
        if self._anim is not None:
            return
        anim = QPropertyAnimation(self, b"opacity", self)
        anim.setStartValue(1.0)
        anim.setEndValue(0.4)
        anim.setDuration(800)
        anim.setLoopCount(-1)
        anim.start()
        self._anim = anim  # keep a reference so it isn't garbage-collected

    def stop_pulse(self):
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self._opacity = 1.0
        self.update()
