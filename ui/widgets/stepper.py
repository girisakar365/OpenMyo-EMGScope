from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget


class Stepper(QWidget):
    """[label] [-] value [+] cluster, spacing=0 so buttons sit flush per
    DESIGN.md ('Incremental Controls ... clustered horizontally, no gap')."""

    def __init__(self, label: str, value: str, on_dec, on_inc, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        label_widget = QLabel(label)
        label_widget.setProperty("role", "ui-label")

        cluster = QWidget()
        cluster_layout = QHBoxLayout(cluster)
        cluster_layout.setContentsMargins(0, 0, 0, 0)
        cluster_layout.setSpacing(0)

        self.minus = QToolButton(text="\u2212")
        self.minus.setFixedWidth(18)
        self.plus = QToolButton(text="+")
        self.plus.setFixedWidth(18)
        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "data-readout")
        self.value_label.setFixedWidth(56)
        self.value_label.setAlignment(Qt.AlignCenter)

        self.minus.clicked.connect(on_dec)
        self.plus.clicked.connect(on_inc)

        cluster_layout.addWidget(self.minus)
        cluster_layout.addWidget(self.value_label)
        cluster_layout.addWidget(self.plus)

        layout.addWidget(label_widget)
        layout.addWidget(cluster)

    def set_value(self, value: str):
        self.value_label.setText(value)
