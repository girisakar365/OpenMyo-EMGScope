"""
core/dataset_writer.py

Pure I/O module for writing per-trial EMG dataset bundles to disk, matching the
file layout used by Gaddy & Klein, "Digital Voicing of Silent Speech" (EMNLP 2020,
arXiv:2010.02960), so downstream preprocessing/training code written against that
dataset structure can be reused with minimal changes.

This module has no Qt, no audio-device, and no acquisition dependencies. It only
takes already-captured arrays and metadata and writes them to disk. This keeps it
independently unit-testable per OPENMYO_DAQ_AUDIT_AND_SPEC.md section 8.

File layout written per trial (inside a given session directory):
    {trial_index}_emg.npy      float32 array, shape (T, 8), values in microvolts
    {trial_index}_audio.flac   only written if audio_array is not None
    {trial_index}_info.json    metadata, schema below

Info JSON schema (all keys always present; use null rather than omitting a key):
    subject_id          str
    session_id          str
    trial_index         int
    mode                "silent" | "vocalized"
    prompt_text         str
    sample_rate_emg      int (Hz)
    num_channels         int
    channel_units        str, e.g. "uV"
    sample_rate_audio    int (Hz) or null
    timestamp_start_us   int
    timestamp_end_us     int
    duration_s           float
    device_id            str
    notes                str
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

import numpy as np

try:
    import soundfile as sf
except ImportError:  # audio export is optional at import time
    sf = None


VALID_MODES = {"silent", "vocalized"}


class DatasetWriterError(Exception):
    """Raised when a trial bundle cannot be written or fails validation."""


@dataclass
class TrialInfo:
    subject_id: str
    session_id: str
    trial_index: int
    mode: str
    prompt_text: str
    sample_rate_emg: int
    num_channels: int
    timestamp_start_us: int
    timestamp_end_us: int
    device_id: str
    channel_units: str = "uV"
    sample_rate_audio: Optional[int] = None
    notes: str = ""

    @property
    def duration_s(self) -> float:
        return (self.timestamp_end_us - self.timestamp_start_us) / 1_000_000.0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["duration_s"] = self.duration_s
        return d


def _validate_inputs(emg_array: np.ndarray, audio_array: Optional[np.ndarray], info: TrialInfo) -> None:
    if info.mode not in VALID_MODES:
        raise DatasetWriterError(f"mode must be one of {VALID_MODES}, got {info.mode!r}")

    if emg_array.ndim != 2 or emg_array.shape[1] != info.num_channels:
        raise DatasetWriterError(
            f"emg_array must have shape (T, {info.num_channels}), got {emg_array.shape}"
        )

    if info.mode == "vocalized" and audio_array is None:
        raise DatasetWriterError("mode is 'vocalized' but no audio_array was provided")

    if info.mode == "silent" and audio_array is not None:
        raise DatasetWriterError("mode is 'silent' but an audio_array was provided; silent trials must not include audio")

    if info.mode == "vocalized" and info.sample_rate_audio is None:
        raise DatasetWriterError("mode is 'vocalized' but sample_rate_audio was not set on TrialInfo")

    if info.timestamp_end_us <= info.timestamp_start_us:
        raise DatasetWriterError(
            f"timestamp_end_us ({info.timestamp_end_us}) must be greater than "
            f"timestamp_start_us ({info.timestamp_start_us})"
        )


def save_trial_bundle(
    session_dir: Path,
    emg_array: np.ndarray,
    info: TrialInfo,
    audio_array: Optional[np.ndarray] = None,
) -> dict:
    """
    Write one trial's EMG (+ optional audio) + metadata to session_dir.

    Args:
        session_dir: directory for this recording session; created if missing.
        emg_array: float32/float64 array, shape (T, num_channels), already
            converted to microvolts. Will be cast to float32 on write.
        info: TrialInfo describing this trial. info.trial_index determines
            the file name prefix.
        audio_array: 1-D float array of audio samples, required if
            info.mode == "vocalized", must be None if info.mode == "silent".

    Returns:
        dict mapping file kind ("emg", "audio", "info") to the Path written.
        "audio" key is omitted if no audio was written.

    Raises:
        DatasetWriterError: on any schema/consistency violation. No files are
        written if validation fails (validate-then-write, not write-then-fail).
    """
    _validate_inputs(emg_array, audio_array, info)

    session_dir = Path(session_dir)
    session_dir.mkdir(parents=True, exist_ok=True)

    prefix = str(info.trial_index)
    emg_path = session_dir / f"{prefix}_emg.npy"
    info_path = session_dir / f"{prefix}_info.json"
    audio_path = session_dir / f"{prefix}_audio.flac"

    if emg_path.exists() or info_path.exists() or audio_path.exists():
        raise DatasetWriterError(
            f"trial_index {info.trial_index} already has files in {session_dir}; "
            "refusing to overwrite an existing trial bundle"
        )

    written: dict = {}

    # Write to temporary names first, then rename, so a crash mid-write never
    # leaves a partially-written file under the final trial filename.
    tmp_emg_path = emg_path.with_suffix(".npy.tmp")
    np.save(tmp_emg_path, emg_array.astype(np.float32), allow_pickle=False)
    tmp_emg_path.rename(emg_path)
    written["emg"] = emg_path

    if audio_array is not None:
        if sf is None:
            # Roll back the emg file we already wrote, since a vocalized trial
            # without its audio is not a valid bundle.
            emg_path.unlink(missing_ok=True)
            raise DatasetWriterError(
                "audio_array was provided but the 'soundfile' package is not installed"
            )
        tmp_audio_path = audio_path.with_suffix(".flac.tmp")
        sf.write(str(tmp_audio_path), audio_array, info.sample_rate_audio, format="FLAC")
        tmp_audio_path.rename(audio_path)
        written["audio"] = audio_path

    tmp_info_path = info_path.with_suffix(".json.tmp")
    with open(tmp_info_path, "w", encoding="utf-8") as f:
        json.dump(info.to_dict(), f, ensure_ascii=False, indent=2)
    tmp_info_path.rename(info_path)
    written["info"] = info_path

    return written


def discard_partial_trial(session_dir: Path, trial_index: int) -> None:
    """
    Remove any files associated with an aborted trial. Used by the recorder's
    abort path to guarantee that a started-then-cancelled trial never leaves
    partial files behind. Safe to call even if no files exist yet.
    """
    session_dir = Path(session_dir)
    prefix = str(trial_index)
    for suffix in ("_emg.npy", "_emg.npy.tmp", "_audio.flac", "_audio.flac.tmp",
                   "_info.json", "_info.json.tmp"):
        path = session_dir / f"{prefix}{suffix}"
        path.unlink(missing_ok=True)


def load_trial_bundle(session_dir: Path, trial_index: int) -> dict:
    """
    Load a previously saved trial bundle back into memory. Mainly useful for
    tests and for export utilities (to_bdf.py / to_csv.py).

    Returns:
        dict with keys "emg" (np.ndarray), "audio" (np.ndarray or None),
        "info" (dict).
    """
    session_dir = Path(session_dir)
    prefix = str(trial_index)

    info_path = session_dir / f"{prefix}_info.json"
    if not info_path.exists():
        raise DatasetWriterError(f"no info.json found for trial {trial_index} in {session_dir}")
    with open(info_path, "r", encoding="utf-8") as f:
        info = json.load(f)

    emg_path = session_dir / f"{prefix}_emg.npy"
    emg_array = np.load(emg_path, allow_pickle=False)

    audio_array = None
    audio_path = session_dir / f"{prefix}_audio.flac"
    if audio_path.exists():
        if sf is None:
            raise DatasetWriterError(
                "audio file present but 'soundfile' package is not installed to read it"
            )
        audio_array, _sr = sf.read(str(audio_path))

    return {"emg": emg_array, "audio": audio_array, "info": info}
