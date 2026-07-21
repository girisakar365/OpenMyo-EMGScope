"""
core/port_detect.py — serial port discovery, ranked by likelihood of being
the EMG-SCOPE board (or a compatible USB-serial bridge) rather than some
unrelated system serial device.

Consumed by `ui/panels/control_panel.py` to populate the Port dropdown
(EMG_SCOPE_v3_Review_and_Spec.md §2.3) and by `core/serial_worker.py` to
auto-select a port when none is explicitly configured.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from serial.tools import list_ports

# (VID, PID) -> friendly board name, for exact matches
KNOWN_BOARDS = {
    ("2341", "0043"): "Arduino Uno",
    ("2341", "0001"): "Arduino Uno",
    ("1a86", "7523"): "CH340 (common ESP32/Uno clone)",
    ("10c4", "ea60"): "CP210x (common ESP32 dev board)",
    ("0403", "6001"): "FTDI FT232",
    ("303a", "1001"): "ESP32-S/C native USB",
}

# Fallback substring match against description/manufacturer/product/hwid
BRIDGE_KEYWORDS = ("arduino", "ch340", "cp210", "ftdi", "usbserial", "usbmodem", "wchusbserial")


@dataclass
class PortInfo:
    device: str            # e.g. "COM5" or "/dev/ttyUSB0"
    description: str
    likely_board: Optional[str] = None  # set only on an exact VID/PID match


def find_ports_ranked() -> List[PortInfo]:
    """
    Return every detected serial port, with likely EMG-SCOPE / dev-board
    ports first (exact VID/PID match), then keyword-matched USB-serial
    bridges, then everything else. Never raises — an empty list just
    means nothing is plugged in.
    """
    exact, keyword, other = [], [], []
    for p in list_ports.comports():
        vid = f"{p.vid:04x}" if p.vid else None
        pid = f"{p.pid:04x}" if p.pid else None
        board_name = KNOWN_BOARDS.get((vid, pid)) if vid and pid else None
        info = PortInfo(device=p.device, description=p.description or "", likely_board=board_name)

        if board_name:
            exact.append(info)
            continue

        haystack = " ".join(
            filter(None, [p.description, p.manufacturer, p.product, p.hwid])
        ).lower()
        if any(keyword_ in haystack for keyword_ in BRIDGE_KEYWORDS):
            keyword.append(info)
        else:
            other.append(info)

    return exact + keyword + other


def find_best_port() -> Optional[str]:
    """Convenience wrapper: just the top-ranked device path, or None."""
    ranked = find_ports_ranked()
    return ranked[0].device if ranked else None
