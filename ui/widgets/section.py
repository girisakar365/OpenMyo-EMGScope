from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget


def make_section_title(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setProperty("role", "panel-title")
    return lbl


class CollapsibleSection(QWidget):
    """One collapsible section of the control panel (Hardware Config, Record,
    Plot Mode Settings, Filters, Display, Signal Quality, Acquisition).

    10px vertical / 12px horizontal padding per DESIGN.md spacing tokens.
    """

    def __init__(self, title: str, parent=None, collapsible: bool = True, expanded: bool = True):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QWidget()
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(12, 10, 12, 6)
        header_layout.setSpacing(0)

        title_row = QPushButton(f"\u25c6 {title.upper()}") if collapsible else None
        if collapsible:
            title_row.setFlat(True)
            title_row.setCursor(Qt.PointingHandCursor)
            title_row.setStyleSheet(
                "text-align:left; border:none; background:transparent; "
                "font-size:9px; letter-spacing:1px; padding:0;"
            )
            title_row.clicked.connect(self._toggle)
            header_layout.addWidget(title_row)
        else:
            lbl = QLabel(f"\u25c6 {title.upper()}")
            lbl.setProperty("role", "panel-title")
            header_layout.addWidget(lbl)

        self._title_btn = title_row
        outer.addWidget(header)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(12, 0, 12, 10)
        self.body_layout.setSpacing(6)
        outer.addWidget(self.body)

        divider = QFrame()
        divider.setProperty("role", "divider")
        divider.setFrameShape(QFrame.HLine)
        outer.addWidget(divider)

        self._expanded = expanded
        self.body.setVisible(expanded)

    def _toggle(self):
        self._expanded = not self._expanded
        self.body.setVisible(self._expanded)

    def add_widget(self, widget):
        self.body_layout.addWidget(widget)

    def add_layout(self, layout):
        self.body_layout.addLayout(layout)
