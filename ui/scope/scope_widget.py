"""
The Scope: for Raw/FFT/PSD/Envelope, each channel gets its own small
PlotWidget via ChannelGrid (see channel_grid.py) instead of 8 traces
overlaid on one shared plot — each is independently readable and labeled
with its short name (LZM, LMN, ...) right beside it. Spectrogram stays a
single focused plot with a channel selector, since it's explicitly a
single-channel view per the v3 spec.

Raw/Envelope stay near 60 FPS via plain setData(); FFT/PSD tick at 10 Hz and
Spectrogram at 5 Hz on separate QTimers, fully decoupled from the raw
redraw loop (v3 spec Part 5).
"""

import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QLabel, QStackedWidget, QVBoxLayout, QWidget

from ..theme import CHANNEL_COLORS
from .channel_grid import ChannelGrid
from .compute import (
    SPECTROGRAM_COLORMAP_COLORS, SPECTROGRAM_COLORMAP_STOPS,
    compute_fft, compute_psd, compute_spectrogram,
)
from .ring_buffer import RingBuffer

pg.setConfigOption("background", "#0e0e13")   # surface-container-lowest
pg.setConfigOption("foreground", "#8888a0")   # text-secondary

GRID_MODES = ("raw", "fft", "psd", "envelope")


class ScopeWidget(QWidget):
    mode_changed = Signal(str)

    def __init__(self, channels=None, fs: float = 1000.0, parent=None):
        super().__init__(parent)
        self.channels = channels or list(CHANNEL_COLORS.keys())
        self.fs = fs
        self.mode = "raw"
        self.spectrogram_channel = self.channels[0]
        self.window_seconds = 2.0
        self.freq_window_samples = 1024
        self.buffer = RingBuffer(self.channels, capacity=int(fs * 30), fs=fs)

        self._raw_timer = None
        self._connected = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Per-channel grid (Raw/FFT/PSD/Envelope) — the default, readable view.
        self.grid = ChannelGrid({ch: CHANNEL_COLORS[ch] for ch in self.channels})

        # Single focused plot (Spectrogram only).
        self.single_plot = pg.PlotWidget()
        self.single_plot.showGrid(x=True, y=True, alpha=0.15)
        self.single_plot.getAxis("left").setPen(pg.mkPen("#222230"))
        self.single_plot.getAxis("bottom").setPen(pg.mkPen("#222230"))
        self._image_item = None
        self._colorbar = None

        self.stack = QStackedWidget()
        self.stack.addWidget(self.grid)
        self.stack.addWidget(self.single_plot)
        layout.addWidget(self.stack)

        # Cursors + trigger line for Raw mode, one instance per grid cell
        # (an InfiniteLine can only belong to one plot); synced together.
        self._cursor_lines = {}   # ch_id -> (t1, t2, trigger)
        self._syncing_cursors = False

        # "NO SIGNAL" overlay sits on top of everything, positioned via resizeEvent.
        self._no_signal_label = QLabel("NO SIGNAL", self)
        self._no_signal_label.setAlignment(Qt.AlignCenter)
        self._no_signal_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._no_signal_label.setStyleSheet(
            "color: #555570; font-size: 14px; letter-spacing: 3px; background: transparent;")
        self._no_signal_label.hide()

        # Slow compute timers, decoupled from the 60 FPS raw redraw
        self.freq_timer = QTimer(self)
        self.freq_timer.setInterval(100)  # 10 Hz, FFT/PSD
        self.freq_timer.timeout.connect(self._update_frequency_mode)

        self.spectrogram_timer = QTimer(self)
        self.spectrogram_timer.setInterval(200)  # 5 Hz
        self.spectrogram_timer.timeout.connect(self._update_spectrogram)

        self.set_mode("raw")

    # ---- public API -----------------------------------------------------

    def set_connected(self, connected: bool):
        self._connected = connected
        self._no_signal_label.setVisible(not connected)
        if not connected:
            for cell in self.grid.cells.values():
                cell.set_value_readout(None)

    def set_mode(self, mode: str):
        self.freq_timer.stop()
        self.spectrogram_timer.stop()
        if self._raw_timer is not None:
            self._raw_timer.stop()
            self._raw_timer = None
        self.grid.clear_all_extras()
        self._cursor_lines = {}
        self.mode = mode

        if mode in GRID_MODES:
            self.stack.setCurrentWidget(self.grid)
        else:
            self.stack.setCurrentWidget(self.single_plot)

        if mode == "raw":
            self._setup_raw()
        elif mode == "fft":
            self._setup_fft()
            self.freq_timer.start()
        elif mode == "psd":
            self._setup_psd()
            self.freq_timer.start()
        elif mode == "spectrogram":
            self._setup_spectrogram()
            self.spectrogram_timer.start()
        elif mode == "envelope":
            self._setup_envelope()

        self.mode_changed.emit(mode)

    def set_window_seconds(self, seconds: float):
        self.window_seconds = seconds

    # ---- mode setup -------------------------------------------------------

    def _setup_raw(self):
        self.grid.set_axis_labels("Time", "s", "Amplitude", "\u00b5V")
        self.grid.set_curve_width(1.5)
        for ch_id, cell in self.grid.cells.items():
            t1 = cell.add_extra(pg.InfiniteLine(pos=-0.75, angle=90, movable=True,
                                                 pen=pg.mkPen("#ffcf90", style=Qt.DashLine)))
            t2 = cell.add_extra(pg.InfiniteLine(pos=-0.25, angle=90, movable=True,
                                                 pen=pg.mkPen("#ffcf90", style=Qt.DashLine)))
            trig = cell.add_extra(pg.InfiniteLine(pos=0.0, angle=0, movable=True,
                                                   pen=pg.mkPen("#ffb4ab", style=Qt.DashLine)))
            self._cursor_lines[ch_id] = (t1, t2, trig)
            t1.sigPositionChanged.connect(lambda _, l=t1: self._sync_cursor(l, 0))
            t2.sigPositionChanged.connect(lambda _, l=t2: self._sync_cursor(l, 1))
        self._start_raw_timer()

    def _sync_cursor(self, moved_line, slot: int):
        """Keep the same vertical time-cursor position across all 8 channel
        cells, so T1/T2 read the same instant everywhere (spec: cursors are
        global time markers, not per-channel)."""
        if self._syncing_cursors:
            return
        self._syncing_cursors = True
        x = moved_line.value()
        for lines in self._cursor_lines.values():
            if lines[slot] is not moved_line:
                lines[slot].setValue(x)
        self._syncing_cursors = False

    def _setup_envelope(self):
        self.grid.set_axis_labels("Time", "s", "RMS Amplitude", "\u00b5V")
        self.grid.set_curve_width(2.0)
        for cell in self.grid.cells.values():
            cell.add_extra(pg.InfiniteLine(pos=50, angle=0,
                                            pen=pg.mkPen("#ffcf90", style=Qt.DashLine)))
        self._start_raw_timer()

    def _start_raw_timer(self):
        # Raw/Envelope stay on the fast redraw path — a QTimer close to 60 FPS.
        self._raw_timer = QTimer(self)
        self._raw_timer.setInterval(16)
        self._raw_timer.timeout.connect(self._update_time_domain)
        self._raw_timer.start()

    def _setup_fft(self):
        self.grid.set_axis_labels("Frequency", "Hz", "Magnitude", "\u00b5V")
        self.grid.set_curve_width(1.5)
        for cell in self.grid.cells.values():
            cell.plot.setXRange(0, 500)
            self._add_band_overlay(cell)

    def _setup_psd(self):
        self.grid.set_axis_labels("Frequency", "Hz", "Power", "\u00b5V\u00b2/Hz")
        self.grid.set_curve_width(1.5)
        for cell in self.grid.cells.values():
            cell.plot.setXRange(0, 500)
            self._add_band_overlay(cell)

    def _add_band_overlay(self, cell):
        band = pg.LinearRegionItem(values=(20, 450), brush=pg.mkBrush(70, 241, 197, 25))
        band.setMovable(False)
        cell.add_extra(band)
        notch = pg.InfiniteLine(pos=50, angle=90, pen=pg.mkPen("#ffcf90", style=Qt.DashLine))
        cell.add_extra(notch)

    def _setup_spectrogram(self):
        self.single_plot.clear()
        self.single_plot.setLabel("bottom", "Time", units="s")
        self.single_plot.setLabel("left", "Frequency", units="Hz")
        self._image_item = pg.ImageItem()
        colormap = pg.ColorMap(pos=SPECTROGRAM_COLORMAP_STOPS, color=SPECTROGRAM_COLORMAP_COLORS)
        self._image_item.setLookupTable(colormap.getLookupTable())
        self.single_plot.addItem(self._image_item)
        self._colorbar = pg.ColorBarItem(colorMap=colormap, label="dB")
        self._colorbar.setImageItem(self._image_item, insert_in=self.single_plot.getPlotItem())

    # ---- per-mode update slots --------------------------------------------

    def _update_time_domain(self):
        if not self._connected:
            return
        n = int(self.window_seconds * self.fs)
        for ch_id, cell in self.grid.cells.items():
            envelope = self.mode == "envelope"
            t, y = self.buffer.time_domain_window(n, ch_id, envelope=envelope)
            if len(t) == 0:
                continue
            cell.curve.setData(t, y)
            if len(y):
                cell.set_value_readout(float(y[-1]))

    def _update_frequency_mode(self):
        if not self._connected:
            return
        n = self.freq_window_samples
        for ch_id, cell in self.grid.cells.items():
            window = self.buffer.latest(n, ch_id)
            if len(window) < 8:
                continue
            if self.mode == "fft":
                freqs, mag = compute_fft(window, self.fs)
                cell.curve.setData(freqs, mag)
            else:
                freqs, power = compute_psd(window, self.fs)
                cell.curve.setData(freqs, power)

    def _update_spectrogram(self):
        if not self._connected or self._image_item is None:
            return
        n = int(5 * self.fs)
        window = self.buffer.latest(n, self.spectrogram_channel)
        if len(window) < 64:
            return
        f, t, Sxx_db = compute_spectrogram(window, self.fs)
        self._image_item.setImage(Sxx_db.T, autoLevels=True)
        if len(t) > 1 and len(f) > 1:
            self._image_item.setRect(pg.QtCore.QRectF(t[0], f[0], t[-1] - t[0], f[-1] - f[0]))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._no_signal_label.setGeometry(self.rect())

    def stop_timers(self):
        for t in (self.freq_timer, self.spectrogram_timer, self._raw_timer):
            if t is not None:
                t.stop()
