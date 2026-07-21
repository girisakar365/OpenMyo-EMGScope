#!/usr/bin/env python3
"""
EMG-SCOPE (OpenMyo) v3.0 — desktop frontend entry point.

Run with:
    python main.py

By default this runs against a built-in signal simulator so the UI is fully
exercisable without hardware attached. Pass --hardware to read from a real
serial device selected via the Hardware Config panel.
"""

import argparse
import sys

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow
from ui.theme import build_stylesheet


def main():
    parser = argparse.ArgumentParser(description="EMG-SCOPE v3.0")
    parser.add_argument("--hardware", action="store_true",
                         help="Read from a real serial device instead of the simulator")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    # Bundle fonts rather than relying on them being pre-installed, per SKILL.md.
    for font_path in ("assets/fonts/HankenGrotesk-Regular.ttf",
                       "assets/fonts/HankenGrotesk-Bold.ttf",
                       "assets/fonts/JetBrainsMono-Regular.ttf"):
        QFontDatabase.addApplicationFont(font_path)

    app.setStyleSheet(build_stylesheet())

    window = MainWindow(use_hardware=args.hardware)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
