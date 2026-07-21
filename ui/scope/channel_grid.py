"""
Answers the "one graph with all channels overlaid" gap: instead of a single
shared PlotWidget, ChannelGrid gives each channel its own small PlotWidget
with a colored short-name label beside it (LZM, LMN, ...), arranged in a
2-column grid. X-axes are linked so pan/zoom/time-cursors stay in sync
across channels; each plot keeps independent Y auto-scaling since amplitude
varies a lot channel to channel.

Used for Raw, FFT, PSD, and Envelope modes. Spectrogram stays a single
focused plot (per spec: it's explicitly single-channel) — see scope_widget.py.
"""

import pyqtgraph as pg
from PySide6.QtWidgets import QGridLayout, QLabel, QScrollArea, QVBoxLayout, QWidget


class ChannelPlotCell(QWidget):
    def __init__(self, ch_id: str, meta: dict, parent=None):
        super().__init__(parent)
        self.ch_id = ch_id
        self._extra_items = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)

        header = QWidget()
        from PySide6.QtWidgets import QHBoxLayout
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(6)

        # small colored accent chip so the label reads at a glance, matching
        # the sidebar's left-accent-border language
        accent = QLabel()
        accent.setFixedSize(3, 12)
        accent.setStyleSheet(f"background-color: {meta['color']};")
        header_layout.addWidget(accent)

        name_label = QLabel(meta["short"])
        name_label.setStyleSheet(f"color: {meta['color']}; font-weight: 700; font-size: 10px;")
        name_label.setToolTip(meta["name"])
        header_layout.addWidget(name_label)

        self.value_label = QLabel("--\u00b5V")
        self.value_label.setProperty("role", "data-readout")
        header_layout.addWidget(self.value_label)
        header_layout.addStretch(1)

        layout.addWidget(header)

        self.plot = pg.PlotWidget()
        self.plot.showGrid(x=True, y=True, alpha=0.12)
        self.plot.getAxis("left").setPen(pg.mkPen("#222230"))
        self.plot.getAxis("bottom").setPen(pg.mkPen("#222230"))
        self.plot.setMinimumHeight(200)
        self.curve = self.plot.plot(pen=pg.mkPen(meta["color"], width=1.5))
        layout.addWidget(self.plot, stretch=1)

    def add_extra(self, item):
        self.plot.addItem(item)
        self._extra_items.append(item)
        return item

    def clear_extras(self):
        for item in self._extra_items:
            self.plot.removeItem(item)
        self._extra_items = []

    def set_value_readout(self, microvolts):
        self.value_label.setText("\u2014" if microvolts is None else f"{microvolts:.0f}\u00b5V")


class ChannelGrid(QScrollArea):
    """One channel per row (full width), stacked vertically inside a
    QScrollArea so you can scroll through and see each channel's plot
    clearly at a readable size, rather than cramming 8 into a 2-column grid."""

    def __init__(self, channel_colors: dict, columns: int = 1, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)

        content = QWidget()
        self.setWidget(content)
        grid = QGridLayout(content)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setSpacing(2)

        self.cells = {}
        channel_ids = list(channel_colors.keys())
        for i, ch_id in enumerate(channel_ids):
            cell = ChannelPlotCell(ch_id, channel_colors[ch_id])
            self.cells[ch_id] = cell
            row, col = divmod(i, columns)
            grid.addWidget(cell, row, col)

        # Each plot is kept independent for zooming and panning.

    def set_axis_labels(self, bottom_text: str, bottom_units: str, left_text: str, left_units: str):
        for cell in self.cells.values():
            cell.plot.setLabel("bottom", bottom_text, units=bottom_units)
            cell.plot.setLabel("left", left_text, units=left_units)

    def clear_all_extras(self):
        for cell in self.cells.values():
            cell.clear_extras()

    def set_curve_width(self, width: float):
        for cell in self.cells.values():
            pen = cell.curve.opts.get("pen")
            color = pen.color() if pen is not None else None
            if color is not None:
                cell.curve.setPen(pg.mkPen(color, width=width))
