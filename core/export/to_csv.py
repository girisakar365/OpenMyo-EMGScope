"""
core/export/to_csv.py

Convert a single saved trial's EMG array to a CSV file for quick inspection
in pandas, Excel, or any similar tool.

This is a post-hoc export utility only — it reads from already-saved .npy
files and never touches the live acquisition path. Per the spec, bulk dataset
export is out of scope; use this for single-trial spot-checks.

Usage:
    from core.export.to_csv import export_trial_to_csv
    from pathlib import Path

    out = export_trial_to_csv(
        session_dir=Path("dataset/subject_01/session_2026-07-21_01"),
        trial_index=3,
    )
    print(out)  # Path("dataset/.../3_emg.csv")
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np


class ExportError(Exception):
    """Raised when an export operation fails."""


def export_trial_to_csv(
    session_dir: Path,
    trial_index: int,
    output_path: Path | None = None,
    channel_names: list[str] | None = None,
) -> Path:
    """
    Load ``{trial_index}_emg.npy`` from *session_dir* and write it as a CSV.

    Args:
        session_dir: Directory containing the trial bundle files.
        trial_index: Zero-indexed trial number to export.
        output_path: Destination CSV path. If omitted, the CSV is written next
            to the .npy file as ``{trial_index}_emg.csv``.
        channel_names: Optional list of column headers for the 8 EMG channels.
            Defaults to ``["CH1", "CH2", ..., "CH8"]``.

    Returns:
        Path to the written CSV file.

    Raises:
        ExportError: if the source .npy file does not exist or has unexpected
            shape.
    """
    session_dir = Path(session_dir)
    emg_path = session_dir / f"{trial_index}_emg.npy"

    if not emg_path.exists():
        raise ExportError(f"EMG file not found: {emg_path}")

    emg_array = np.load(emg_path, allow_pickle=False)
    if emg_array.ndim != 2:
        raise ExportError(
            f"Expected 2-D EMG array (T, C), got shape {emg_array.shape}"
        )

    num_channels = emg_array.shape[1]
    if channel_names is None:
        channel_names = [f"CH{i + 1}" for i in range(num_channels)]
    elif len(channel_names) != num_channels:
        raise ExportError(
            f"channel_names has {len(channel_names)} entries but array has "
            f"{num_channels} channels"
        )

    if output_path is None:
        output_path = session_dir / f"{trial_index}_emg.csv"
    else:
        output_path = Path(output_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["sample_index"] + channel_names)
        for i, row in enumerate(emg_array):
            writer.writerow([i] + list(row))

    return output_path
