"""
EMG-SCOPE design tokens, converted from DESIGN.md.

Import TOKENS for anything computed in code (PyQtGraph colors, per-channel
lookups) and build_stylesheet() for static QSS applied once at app level.
"""

TOKENS = {
    # surfaces (dark -> light, use for tonal layering instead of shadows)
    "surface_container_lowest": "#0e0e13",
    "surface_container_low": "#1b1b20",
    "surface_container": "#1f1f25",
    "surface_container_high": "#2a292f",
    "surface_container_highest": "#35343a",
    "surface": "#131318",
    "surface_bright": "#39383e",
    "on_surface": "#e4e1e9",
    "on_surface_variant": "#bacac2",
    "outline": "#85948d",
    "outline_variant": "#3b4a44",

    # semantic accents
    "primary": "#46f1c5",  # go / connected / active
    "on_primary": "#00382b",
    "primary_container": "#00d4aa",
    "on_primary_container": "#005643",
    "secondary": "#ffcf90",  # warning / recording / mid-quality
    "on_secondary": "#452b00",
    "secondary_container": "#ffaa00",
    "on_secondary_container": "#694300",
    "tertiary": "#ffcbc6",  # danger / error / clipping
    "on_tertiary": "#680009",
    "tertiary_container": "#ffa39c",
    "error": "#ffb4ab",
    "on_error": "#690005",
    "error_container": "#93000a",

    # legacy/simple aliases also seen in the mock's CSS vars
    "bg_secondary": "#111118",
    "bg_tertiary": "#1a1a24",
    "text_primary": "#e8e8f0",
    "text_secondary": "#8888a0",
    "text_muted": "#555570",
    "border": "#222230",

    # v3.0 additions
    "surface_disabled": "#0e0e13",
    "text_disabled": "#3a3a45",
    "border_focus": "#46f1c5",
    "overlay_backdrop": "#0a0a0f99",
}

# 8-channel identity color map — reserved for traces, sidebar accents, and
# signal-quality bars ONLY. Never reuse for generic UI chrome.
CHANNEL_COLORS = {
    "CH1": {"short": "LZM", "name": "Left Zygomaticus Major", "color": "#00d4aa"},
    "CH2": {"short": "LMN", "name": "Left Mentalis", "color": "#ff6b35"},
    "CH3": {"short": "LSM", "name": "Left Submandibular", "color": "#4ecdc4"},
    "CH4": {"short": "LCT", "name": "Left Cricothyroid", "color": "#ffe66d"},
    "CH5": {"short": "RMA", "name": "Right Masseter (Anterior)", "color": "#a8e6cf"},
    "CH6": {"short": "RDA", "name": "Right Depressor Anguli Oris", "color": "#ff8b94"},
    "CH7": {"short": "RZM", "name": "Right Zygomaticus Major", "color": "#c7ceea"},
    "CH8": {"short": "RMP", "name": "Right Masseter (Posterior)", "color": "#ffd93d"},
}

# Plot-mode accent tints (v3 spec, Part 1.3)
PLOT_MODE_ACCENTS = {
    "raw": "#46f1c5",
    "fft": "#ffaa00",
    "psd": "#c7ceea",
    "spectrogram": "#ff6b35",
    "envelope": "#a8e6cf",
}

PLOT_MODES = ["raw", "fft", "psd", "spectrogram", "envelope"]
PLOT_MODE_LABELS = {
    "raw": "Raw",
    "fft": "FFT",
    "psd": "PSD",
    "spectrogram": "Spectrogram",
    "envelope": "Envelope",
}

FONT_MONO = "JetBrains Mono"
FONT_UI = "Hanken Grotesk"

# Spacing tokens (px)
SPACING = {
    "toolbar_h": 36,
    "scope_bar_h": 32,
    "status_bar_h": 28,
    "sidebar_w": 60,  # widened slightly from the 52px spec for a 2-line label, per SKILL.md
    "control_panel_w": 280,
    "container_padding": 12,
    "stack_gap": 4,
}

QSS_TEMPLATE = """
QWidget {{
    background-color: {surface};
    color: {text_primary};
    font-family: "Hanken Grotesk";
    font-size: 10px;
}}

QMainWindow {{
    background-color: {surface_container_lowest};
}}

QToolTip {{
    background-color: {bg_tertiary};
    color: {text_secondary};
    border: 1px solid {border};
    padding: 4px 6px;
    font-family: "Hanken Grotesk";
    font-size: 8px;
}}

/* Sharp corners everywhere by default */
QPushButton, QComboBox, QLineEdit, QAbstractSpinBox {{
    border-radius: 0px;
    border: 1px solid {border};
    background-color: {bg_tertiary};
    padding: 3px 6px;
}}

QPushButton {{
    padding: 4px 10px;
}}
QPushButton:hover {{
    background-color: {surface_container_high};
}}
QPushButton:pressed {{
    background-color: {surface_container};
}}
QPushButton:disabled, QComboBox:disabled {{
    background-color: {surface_disabled};
    color: {text_disabled};
    border-color: {border};
}}
QPushButton:focus, QComboBox:focus, QLineEdit:focus {{
    border: 1px solid {border_focus};
}}

QComboBox::drop-down {{
    border: none;
    width: 16px;
}}
QComboBox QAbstractItemView {{
    background-color: {bg_tertiary};
    color: {text_primary};
    border: 1px solid {border};
    selection-background-color: {surface_container_high};
    outline: none;
}}

/* Dynamic-property-driven connect button states */
QPushButton[state="disconnected"] {{
    background-color: {bg_tertiary};
    color: {text_primary};
    border-color: {border};
}}
QPushButton[state="connecting"] {{
    background-color: {secondary_container};
    color: {on_secondary};
    border-color: {secondary_container};
}}
QPushButton[state="connected"] {{
    background-color: {primary_container};
    color: {on_primary_container};
    border-color: {primary_container};
}}
QPushButton[state="error"] {{
    background-color: {error_container};
    color: {on_error};
    border-color: {error_container};
}}

QLabel[role="data-readout"] {{
    font-family: "JetBrains Mono";
    font-size: 9px;
    color: {text_primary};
}}

QLabel[role="panel-title"] {{
    font-size: 9px;
    color: {text_secondary};
}}

QLabel[role="ui-label"] {{
    font-size: 10px;
    color: {text_secondary};
}}

QLabel[role="channel-header"] {{
    font-size: 10px;
    font-weight: 700;
    color: {text_primary};
}}

QLabel[role="brand-logo"] {{
    font-size: 11px;
    font-weight: 700;
    color: {text_primary};
    letter-spacing: 1px;
}}

QFrame[role="divider"] {{
    background-color: {border};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

QFrame[role="panel"] {{
    background-color: {bg_secondary};
    border: 1px solid {border};
}}

QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: {surface};
    width: 8px;
}}
QScrollBar::handle:vertical {{
    background: {surface_container_high};
    min-height: 20px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QToolButton {{
    border: 1px solid {border};
    border-radius: 0px;
    background-color: {bg_tertiary};
    color: {text_primary};
    padding: 2px 8px;
}}
QToolButton:hover {{
    background-color: {surface_container_high};
}}
"""


def build_stylesheet() -> str:
    return QSS_TEMPLATE.format(**TOKENS)
