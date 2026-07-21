from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from core.port_detect import find_ports_ranked
from ..state import ConnState
from ..theme import CHANNEL_COLORS, SPACING
from ..widgets import CollapsibleSection, ConnectButton, PillToggle, StatusDot

BAUD_PRESETS = ["9600", "19200", "38400", "57600", "115200", "230400", "460800", "921600", "1000000"]


class ControlPanel(QScrollArea):
    """Fixed 220px control panel, per v3 spec Part 4 proposed order:
    1 Hardware Config, 2 Record, 3 Plot Mode Settings, 4 Filters,
    5 Display, 6 Signal Quality, 7 Acquisition. Held in a QScrollArea
    since this list is already long and expected to grow (SKILL.md)."""

    def __init__(self, app_state, scope_widget, serial_controller, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self.scope = scope_widget
        self.serial = serial_controller

        self.setFixedWidth(SPACING["control_panel_w"])
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        content = QWidget()
        content.setProperty("role", "panel")
        self.setWidget(content)

        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_hardware_section())
        layout.addWidget(self._build_record_section())
        layout.addWidget(self._build_plot_mode_section())
        layout.addWidget(self._build_filters_section())
        layout.addWidget(self._build_display_section())
        layout.addWidget(self._build_signal_quality_section())
        layout.addWidget(self._build_acquisition_section())
        layout.addStretch(1)

        self.app_state.connection_changed.connect(self._on_connection_changed)
        self.app_state.recording_changed.connect(self._on_recording_changed)
        self.app_state.packet_count_changed.connect(self._on_packets)
        self.app_state.channel_quality_changed.connect(self._on_quality)

    # ---- Part 2: Hardware Config -----------------------------------------

    def _build_hardware_section(self):
        section = CollapsibleSection("Hardware Config")

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setContentsMargins(0, 4, 0, 4)

        self.port_combo = QComboBox()
        self.port_combo.setEditable(True)  # allow manual entry, e.g. /dev/ttyACM0
        self.port_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.port_combo.setMinimumContentsLength(8)
        port_row = QWidget()
        port_row_layout = QHBoxLayout(port_row)
        port_row_layout.setContentsMargins(0, 0, 0, 0)
        port_row_layout.setSpacing(4)
        port_row_layout.addWidget(self.port_combo, stretch=1)
        refresh_btn = QPushButton("\u21bb")
        refresh_btn.setFixedWidth(22)
        refresh_btn.setToolTip("Re-scan ports")
        refresh_btn.clicked.connect(self._refresh_ports)
        port_row_layout.addWidget(refresh_btn)
        self._refresh_ports()
        form.addRow(self._label("Port"), port_row)

        self.baud_combo = QComboBox()
        self.baud_combo.setEditable(True)
        self.baud_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.baud_combo.addItems(BAUD_PRESETS)
        self.baud_combo.setCurrentText("115200")
        form.addRow(self._label("Baud Rate"), self.baud_combo)

        section.add_layout(form)

        self.connect_btn = ConnectButton()
        self.connect_btn.clicked.connect(self._on_connect_clicked)
        section.add_widget(self.connect_btn)

        status_row = QWidget()
        row_layout = QHBoxLayout(status_row)
        row_layout.setContentsMargins(0, 4, 0, 0)
        self.hw_status_dot = StatusDot(color="#555570")
        self.hw_status_label = QLabel("Disconnected")
        self.hw_status_label.setProperty("role", "ui-label")
        row_layout.addWidget(self.hw_status_dot)
        row_layout.addWidget(self.hw_status_label)
        row_layout.addStretch(1)
        section.add_widget(status_row)

        self.packets_label = QLabel("Packets: 0")
        self.packets_label.setProperty("role", "data-readout")
        section.add_widget(self.packets_label)

        return section

    def _refresh_ports(self):
        """Auto-detect ports the way the Arduino IDE does: known board
        VID/PID + USB-serial bridge chips (CH340, CP210x, FTDI, ...) are
        ranked first and starred, everything else detected on the system
        is still listed below so nothing is hidden — just de-prioritized."""
        self.port_combo.clear()
        ports = find_ports_ranked()

        if not ports:
            self.port_combo.addItem("Simulator", userData="Simulator")
            return

        self.port_combo.setEnabled(True)
        added_separator = False
        for i, p in enumerate(ports):
            if p.likely_board:
                label = f"\u2b50 {p.device} \u2014 {p.likely_board}"
            else:
                if not added_separator and i > 0:
                    self.port_combo.insertSeparator(self.port_combo.count())
                    added_separator = True
                label = f"{p.device} \u2014 {p.description}"
            self.port_combo.addItem(label, userData=p.device)

        # Default selection mirrors Arduino IDE behavior: best guess first.
        self.port_combo.setCurrentIndex(0)
        self.port_combo.insertSeparator(self.port_combo.count())
        self.port_combo.addItem("Simulator", userData="Simulator")

    def _on_connect_clicked(self):
        if self.app_state.conn_state == ConnState.CONNECTED:
            self.serial.stop()
        else:
            port = self.port_combo.currentData() or self.port_combo.currentText()
            baud_text = self.baud_combo.currentText()
            baud = int(baud_text) if baud_text.isdigit() else 115200
            self.serial.set_port_and_baud(port, baud)
            self.serial.start()

    def _on_connection_changed(self, state: ConnState, message: str):
        self.connect_btn.set_state(state)
        colors = {
            ConnState.DISCOVERING: "#ffcf90",
            ConnState.DISCONNECTED: "#555570",
            ConnState.CONNECTING: "#ffcf90",
            ConnState.CONNECTED: "#46f1c5",
            ConnState.ERROR: "#ffb4ab",
        }
        labels = {
            ConnState.DISCOVERING: "Scanning...",
            ConnState.DISCONNECTED: "Disconnected",
            ConnState.CONNECTING: "Connecting...",
            ConnState.CONNECTED: "Connected",
            ConnState.ERROR: message or "Error",
        }
        self.hw_status_dot.set_color(colors[state])
        if state in (ConnState.CONNECTING, ConnState.DISCOVERING):
            self.hw_status_dot.start_pulse()
        else:
            self.hw_status_dot.stop_pulse()
        self.hw_status_label.setText(labels[state])
        self.record_btn_enabled(state == ConnState.CONNECTED)

    def _on_packets(self, count: int):
        self.packets_label.setText(f"Packets: {count:,}")

    # ---- Record ------------------------------------------------------------

    def _build_record_section(self):
        section = CollapsibleSection("Record")
        from PySide6.QtWidgets import QPushButton
        self.record_btn = QPushButton("\u25cf START RECORDING")
        self.record_btn.setEnabled(False)
        self.record_btn.setToolTip("Connect device first")
        self.record_btn.clicked.connect(self._toggle_recording)
        section.add_widget(self.record_btn)
        self._record_section = section
        return section

    def record_btn_enabled(self, enabled: bool):
        self.record_btn.setEnabled(enabled)
        self.record_btn.setToolTip("" if enabled else "Connect device first")

    def _toggle_recording(self):
        self.app_state.set_recording(not self.app_state.recording)

    def _on_recording_changed(self, recording: bool):
        self.record_btn.setText("\u25a0 STOP RECORDING" if recording else "\u25cf START RECORDING")

    # ---- Part 4: Plot Mode Settings (dynamic, per active mode) -----------

    def _build_plot_mode_section(self):
        section = CollapsibleSection("Plot Mode Settings")
        self.mode_stack = QStackedWidget()
        self._mode_pages = {}

        self._mode_pages["raw"] = self._raw_settings_page()
        self._mode_pages["fft"] = self._fft_settings_page()
        self._mode_pages["psd"] = self._psd_settings_page()
        self._mode_pages["spectrogram"] = self._spectrogram_settings_page()
        self._mode_pages["envelope"] = self._envelope_settings_page()

        for mode in ("raw", "fft", "psd", "spectrogram", "envelope"):
            self.mode_stack.addWidget(self._mode_pages[mode])

        section.add_widget(self.mode_stack)
        self.app_state.plot_mode_changed.connect(self._on_plot_mode_changed)
        return section

    def _on_plot_mode_changed(self, mode: str):
        self.mode_stack.setCurrentWidget(self._mode_pages[mode])

    def _raw_settings_page(self):
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 4, 0, 4)
        window_spin = QSpinBox()
        window_spin.setRange(1, 30)
        window_spin.setValue(2)
        window_spin.valueChanged.connect(lambda v: self.scope.set_window_seconds(v))
        form.addRow(self._label("Window (s)"), window_spin)
        overlay_toggle = PillToggle(checked=True)
        form.addRow(self._label("Overlay traces"), overlay_toggle)
        autoscale_toggle = PillToggle(checked=True)
        form.addRow(self._label("Amp auto-scale"), autoscale_toggle)
        return page

    def _fft_settings_page(self):
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 4, 0, 4)
        size_combo = QComboBox()
        size_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        size_combo.addItems(["256", "512", "1024", "2048"])
        size_combo.setCurrentText("1024")
        size_combo.currentTextChanged.connect(
            lambda v: setattr(self.scope, "freq_window_samples", int(v)))
        form.addRow(self._label("Window size"), size_combo)
        window_fn = QComboBox()
        window_fn.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        window_fn.addItems(["Rectangular", "Hann", "Hamming"])
        window_fn.setCurrentText("Hann")
        form.addRow(self._label("Window fn"), window_fn)
        log_toggle = PillToggle(checked=True)
        form.addRow(self._label("Log scale"), log_toggle)
        peak_hold = PillToggle(checked=False)
        form.addRow(self._label("Peak hold"), peak_hold)
        return page

    def _psd_settings_page(self):
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 4, 0, 4)
        seg_combo = QComboBox()
        seg_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        seg_combo.addItems(["128", "256", "512"])
        seg_combo.setCurrentText("256")
        form.addRow(self._label("Segment length"), seg_combo)
        overlap_spin = QSpinBox()
        overlap_spin.setRange(0, 90)
        overlap_spin.setValue(50)
        overlap_spin.setSuffix("%")
        form.addRow(self._label("Overlap"), overlap_spin)
        window_fn = QComboBox()
        window_fn.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        window_fn.addItems(["Hann", "Hamming"])
        form.addRow(self._label("Window fn"), window_fn)
        noise_floor_toggle = PillToggle(checked=True)
        form.addRow(self._label("Noise floor ref"), noise_floor_toggle)
        return page

    def _spectrogram_settings_page(self):
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 4, 0, 4)
        channel_combo = QComboBox()
        channel_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for ch_id, meta in CHANNEL_COLORS.items():
            channel_combo.addItem(f"{ch_id} \u2014 {meta['short']}", userData=ch_id)
        channel_combo.currentIndexChanged.connect(
            lambda i: setattr(self.scope, "spectrogram_channel", channel_combo.itemData(i)))
        form.addRow(self._label("Channel"), channel_combo)
        size_combo = QComboBox()
        size_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        size_combo.addItems(["128", "256", "512"])
        size_combo.setCurrentText("256")
        form.addRow(self._label("Window size"), size_combo)
        overlap_spin = QSpinBox()
        overlap_spin.setRange(0, 90)
        overlap_spin.setValue(50)
        overlap_spin.setSuffix("%")
        form.addRow(self._label("Overlap"), overlap_spin)
        return page

    def _envelope_settings_page(self):
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 4, 0, 4)
        rms_combo = QComboBox()
        rms_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        rms_combo.addItems(["50", "100", "200", "500"])
        rms_combo.setCurrentText("100")
        rms_combo.currentTextChanged.connect(
            lambda v: self.scope.buffer.set_rms_window_ms(float(v)))
        form.addRow(self._label("RMS window (ms)"), rms_combo)
        threshold_spin = QSpinBox()
        threshold_spin.setRange(0, 1000)
        threshold_spin.setValue(50)
        threshold_spin.setSuffix("\u00b5V")
        form.addRow(self._label("Threshold"), threshold_spin)
        raw_toggle = PillToggle(checked=False)
        form.addRow(self._label("Show raw trace"), raw_toggle)
        return page

    # ---- Filters -------------------------------------------------------

    def _build_filters_section(self):
        section = CollapsibleSection("DSP Filters")
        form = QFormLayout()
        form.setContentsMargins(0, 4, 0, 4)
        bandpass_toggle = PillToggle(checked=True)
        form.addRow(self._label("Bandpass 20-450Hz"), bandpass_toggle)
        notch_toggle = PillToggle(checked=True)
        form.addRow(self._label("Notch 50/60Hz"), notch_toggle)
        envelope_toggle = PillToggle(checked=False)
        form.addRow(self._label("Envelope filter"), envelope_toggle)
        section.add_layout(form)
        return section

    # ---- Display -------------------------------------------------------

    def _build_display_section(self):
        section = CollapsibleSection("Display")
        form = QFormLayout()
        form.setContentsMargins(0, 4, 0, 4)
        grid_toggle = PillToggle(checked=True)
        form.addRow(self._label("Show grid"), grid_toggle)
        cursors_toggle = PillToggle(checked=True)
        form.addRow(self._label("Show cursors"), cursors_toggle)
        section.add_layout(form)
        return section

    # ---- Signal Quality --------------------------------------------------

    def _build_signal_quality_section(self):
        section = CollapsibleSection("Signal Quality")
        self.quality_bars = {}
        for ch_id, meta in CHANNEL_COLORS.items():
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 1, 0, 1)
            label = QLabel(meta["short"])
            label.setProperty("role", "ui-label")
            label.setFixedWidth(32)
            bar = _QualityBar(meta["color"])
            row_layout.addWidget(label)
            row_layout.addWidget(bar)
            self.quality_bars[ch_id] = bar
            section.add_widget(row)
        return section

    def _on_quality(self, values: dict):
        for ch_id, q in values.items():
            if ch_id in self.quality_bars:
                self.quality_bars[ch_id].set_value(q)

    # ---- Acquisition -----------------------------------------------------

    def _build_acquisition_section(self):
        section = CollapsibleSection("Acquisition", expanded=False)
        form = QFormLayout()
        form.setContentsMargins(0, 4, 0, 4)
        fs_combo = QComboBox()
        fs_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        fs_combo.addItems(["500", "1000", "2000"])
        fs_combo.setCurrentText("1000")
        form.addRow(self._label("Sample rate (Hz)"), fs_combo)
        section.add_layout(form)
        return section

    # ---- shared helpers --------------------------------------------------

    @staticmethod
    def _label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setProperty("role", "ui-label")
        return lbl


class _QualityBar(QWidget):
    """Thin custom-painted bar: height/fill reflects a 0-1 quality value,
    colored with that channel's identity color."""

    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        from PySide6.QtGui import QColor
        self._color = QColor(color)
        self._value = 0.0
        self.setFixedHeight(6)

    def set_value(self, value: float):
        self._value = max(0.0, min(1.0, value))
        self.update()

    def paintEvent(self, event):
        from PySide6.QtGui import QPainter, QColor
        p = QPainter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#222230"))
        p.drawRect(self.rect())
        if self._value > 0:
            w = int(self.width() * self._value)
            p.setBrush(self._color)
            p.drawRect(0, 0, w, self.height())
