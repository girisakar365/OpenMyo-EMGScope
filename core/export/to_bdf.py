"""
core/export/to_bdf.py

Concatenate all trial bundles in a session into a single annotated BDF+ file
for use with MNE, EDFbrowser, or any other standard biosignal tooling.

Each trial is written as a continuous segment; onset annotations mark each
trial boundary with the trial's mode and prompt_text for easy epoch extraction
downstream.

This is a post-hoc export utility only — it reads from already-saved .npy /
.json files and never touches the live acquisition path.

Requires: pyedflib >= 0.1.22
    pip install pyedflib

Usage:
    from core.export.to_bdf import export_session_to_bdf
    from pathlib import Path

    out = export_session_to_bdf(
        session_dir=Path("dataset/subject_01/session_2026-07-21_01"),
        output_path=Path("exports/session_2026-07-21_01.bdf"),
    )
    print(out)  # Path("exports/session_2026-07-21_01.bdf")
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

try:
    import pyedflib
except ImportError:
    pyedflib = None  # type: ignore[assignment]


class BdfExportError(Exception):
    """Raised when a BDF export operation fails."""


def _find_trial_indices(session_dir: Path) -> list[int]:
    """Return sorted list of trial indices present in *session_dir*."""
    indices = []
    for p in session_dir.glob("*_info.json"):
        try:
            indices.append(int(p.stem.split("_")[0]))
        except ValueError:
            pass
    return sorted(indices)


def export_session_to_bdf(
    session_dir: Path,
    output_path: Path | None = None,
    channel_names: list[str] | None = None,
) -> Path:
    """
    Concatenate all trials in *session_dir* into one annotated BDF+ file.

    Each trial is appended as a contiguous block of EMG samples. A BDF+
    annotation is inserted at each trial onset, carrying the trial index,
    mode (``silent`` / ``vocalized``), and ``prompt_text``.

    Args:
        session_dir: Directory containing the trial bundle files.
        output_path: Destination .bdf path. Defaults to
            ``{session_dir}/{session_dir.name}.bdf``.
        channel_names: List of 8 channel labels. Defaults to
            ``["CH1", ..., "CH8"]``.

    Returns:
        Path to the written BDF file.

    Raises:
        BdfExportError: if pyedflib is not installed, no trials are found, or
            any trial's data is inconsistent.
    """
    if pyedflib is None:
        raise BdfExportError(
            "pyedflib is required for BDF export. Install it with: pip install pyedflib"
        )

    session_dir = Path(session_dir)
    trial_indices = _find_trial_indices(session_dir)
    if not trial_indices:
        raise BdfExportError(f"No trial bundles found in {session_dir}")

    if output_path is None:
        output_path = session_dir / f"{session_dir.name}.bdf"
    else:
        output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # --- Load all trials and collect metadata ---------------------------
    all_emg: list[np.ndarray] = []      # each: (T_i, 8)
    all_infos: list[dict] = []
    sample_rate: int | None = None

    for idx in trial_indices:
        info_path = session_dir / f"{idx}_info.json"
        emg_path = session_dir / f"{idx}_emg.npy"

        if not info_path.exists():
            raise BdfExportError(f"Missing info JSON for trial {idx}: {info_path}")
        if not emg_path.exists():
            raise BdfExportError(f"Missing EMG file for trial {idx}: {emg_path}")

        with open(info_path, "r", encoding="utf-8") as f:
            info = json.load(f)
        emg = np.load(emg_path, allow_pickle=False)  # (T, 8), float32, µV

        if emg.ndim != 2 or emg.shape[1] != 8:
            raise BdfExportError(
                f"Trial {idx}: expected EMG shape (T, 8), got {emg.shape}"
            )

        trial_fs = info.get("sample_rate_emg", 1000)
        if sample_rate is None:
            sample_rate = trial_fs
        elif trial_fs != sample_rate:
            raise BdfExportError(
                f"Trial {idx} has sample_rate_emg={trial_fs}, "
                f"but previous trials have {sample_rate}. "
                "All trials in a session must share the same sample rate."
            )

        all_emg.append(emg)
        all_infos.append(info)

    assert sample_rate is not None  # always set after first iteration

    num_channels = 8
    if channel_names is None:
        channel_names = [f"CH{i + 1}" for i in range(num_channels)]

    # Concatenate all trials into one continuous signal matrix (8, T_total)
    full_emg = np.concatenate(all_emg, axis=0).T.astype(np.float64)  # (8, T_total)

    # --- Write BDF+ file -----------------------------------------------
    f = pyedflib.EdfWriter(str(output_path), num_channels, file_type=pyedflib.FILETYPE_BDFPLUS)
    try:
        header = {
            "technician": "",
            "recording_additional": "",
            "patientname": all_infos[0].get("subject_id", ""),
            "patient_additional": "",
            "patientcode": all_infos[0].get("subject_id", ""),
            "equipment": all_infos[0].get("device_id", ""),
            "admincode": all_infos[0].get("session_id", ""),
        }
        f.setHeader(header)

        for ch_idx in range(num_channels):
            f.setSignalHeader(ch_idx, {
                "label": channel_names[ch_idx],
                "dimension": "uV",
                "sample_rate": sample_rate,
                "physical_min": -10000.0,
                "physical_max": 10000.0,
                "digital_min": -32768,
                "digital_max": 32767,
                "transducer": "EMG electrode",
                "prefilter": "",
            })

        # Write signal data
        f.writeSamples(full_emg)

        # Write annotations — one per trial onset
        cumulative_samples = 0
        for info, emg in zip(all_infos, all_emg):
            onset_s = cumulative_samples / sample_rate
            annotation = (
                f"trial={info['trial_index']} "
                f"mode={info['mode']} "
                f"prompt={info.get('prompt_text', '')}"
            )
            f.writeAnnotation(onset_s, -1, annotation)
            cumulative_samples += emg.shape[0]

    finally:
        f.close()

    return output_path
