from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QPushButton, QWidget

from ..theme import PLOT_MODE_LABELS, PLOT_MODES, SPACING
from ..widgets import Stepper


class ScopeToolbar(QWidget):
    """32px scope toolbar (v3 spec Part 3.2): the [Raw]/[Rect]/[RMS] toggle
    group is replaced by a single Mode dropdown to accommodate 5+ modes
    without overflow."""

    def __init__(self, scope_widget, app_state, parent=None):
        super().__init__(parent)
        self.scope = scope_widget
        self.app_state = app_state
        self.setFixedHeight(SPACING["scope_bar_h"])
        self.setProperty("role", "panel")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(16)

        self._time_options = ["100ms", "250ms", "500ms", "1s", "2s", "5s"]
        self._time_idx = 2
        self.time_stepper = Stepper("Time:", self._time_options[self._time_idx],
                                     self._dec_time, self._inc_time)
        layout.addWidget(self.time_stepper)

        self._amp_options = ["50\u00b5V", "100\u00b5V", "200\u00b5V", "500\u00b5V", "1mV"]
        self._amp_idx = 2
        self.amp_stepper = Stepper("Amp:", self._amp_options[self._amp_idx],
                                    self._dec_amp, self._inc_amp)
        layout.addWidget(self.amp_stepper)

        self.trigger_group = QWidget()
        trig_layout = QHBoxLayout(self.trigger_group)
        trig_layout.setContentsMargins(0, 0, 0, 0)
        trig_layout.setSpacing(0)
        self.trigger_buttons = {}
        for i, label in enumerate(["Auto", "Norm", "Single"]):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setChecked(i == 0)
            btn.clicked.connect(lambda checked, l=label: self._select_trigger(l))
            trig_layout.addWidget(btn)
            self.trigger_buttons[label] = btn
        layout.addWidget(self.trigger_group)

        layout.addStretch(1)

        self.mode_combo = QComboBox()
        for mode in PLOT_MODES:
            self.mode_combo.addItem(PLOT_MODE_LABELS[mode], userData=mode)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        layout.addWidget(self.mode_combo)

        # calibrate_btn = QPushButton("\u26a1 Calibrate")
        # snap_btn = QPushButton("\U0001f4f7 Snap")
        # layout.addWidget(calibrate_btn)
        # layout.addWidget(snap_btn)

    def _select_trigger(self, label):
        for name, btn in self.trigger_buttons.items():
            btn.setChecked(name == label)

    def _dec_time(self):
        self._time_idx = max(0, self._time_idx - 1)
        self.time_stepper.set_value(self._time_options[self._time_idx])

    def _inc_time(self):
        self._time_idx = min(len(self._time_options) - 1, self._time_idx + 1)
        self.time_stepper.set_value(self._time_options[self._time_idx])

    def _dec_amp(self):
        self._amp_idx = max(0, self._amp_idx - 1)
        self.amp_stepper.set_value(self._amp_options[self._amp_idx])

    def _inc_amp(self):
        self._amp_idx = min(len(self._amp_options) - 1, self._amp_idx + 1)
        self.amp_stepper.set_value(self._amp_options[self._amp_idx])

    def _on_mode_changed(self, index):
        mode = self.mode_combo.itemData(index)
        self.scope.set_mode(mode)
        self.app_state.set_plot_mode(mode)

    def set_mode(self, mode: str):
        idx = PLOT_MODES.index(mode)
        self.mode_combo.setCurrentIndex(idx)

    def cycle_mode(self):
        idx = (self.mode_combo.currentIndex() + 1) % len(PLOT_MODES)
        self.mode_combo.setCurrentIndex(idx)
