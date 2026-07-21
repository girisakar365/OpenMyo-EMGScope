from PySide6.QtCore import Property, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class PillToggle(QWidget):
    """Fully-rounded 28x14px pill switch — the one intentional rounded-corner
    exception in the shape language, per DESIGN.md."""

    toggled = Signal(bool)

    def __init__(self, on_color="#46f1c5", off_color="#222230", checked=False, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 14)
        self.setCursor(Qt.PointingHandCursor)
        self._checked = checked
        self._on_color = QColor(on_color)
        self._off_color = QColor(off_color)
        self._thumb_x = 16.0 if checked else 2.0
        self._anim = None

    def mousePressEvent(self, event):
        self.set_checked(not self._checked)

    def is_checked(self) -> bool:
        return self._checked

    def set_checked(self, checked: bool, emit: bool = True):
        self._checked = checked
        target = 16.0 if checked else 2.0
        anim = QPropertyAnimation(self, b"thumb_x", self)
        anim.setStartValue(self._thumb_x)
        anim.setEndValue(target)
        anim.setDuration(120)
        anim.start()
        self._anim = anim
        if emit:
            self.toggled.emit(checked)

    def get_thumb_x(self):
        return self._thumb_x

    def set_thumb_x(self, x):
        self._thumb_x = x
        self.update()

    thumb_x = Property(float, get_thumb_x, set_thumb_x)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self._on_color if self._checked else self._off_color)
        p.drawRoundedRect(self.rect(), 7, 7)
        p.setBrush(QColor("#e4e1e9"))
        p.drawEllipse(QRectF(self._thumb_x, 2, 10, 10))
