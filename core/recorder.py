"""
core/recorder.py

TrialRecorder: owns the trial-based recording state machine used by the DAQ
panel to collect the Nepali silent-speech dataset, per OPENMYO_DAQ_AUDIT_AND_SPEC.md.

State machine:
    IDLE -> ARMED -> RECORDING -> SAVING -> IDLE
    (any state) -> IDLE via abort(), discarding the in-progress buffer.

This class does not talk to disk directly -- it delegates to
core/dataset_writer.py. It does not open its own serial/simulator connection --
it subscribes to the sample-delivery signal already marshalled onto the GUI
thread by AcquisitionController (see project_architecture.md /
OPENMYO_BACKEND_ARCHITECTURE.md), so it does not duplicate the acquisition path
and does not interfere with the live scope's RingBuffer consumer.

Trial start/stop is software-driven only (UI keypress), per confirmed decision --
no hardware trigger / button-state channel is implemented here.
"""

from __future__ import annotations

import time
from enum import Enum, auto
from pathlib import Path
from typing import List, Optional, Sequence

import numpy as np
from PySide6.QtCore import QObject, Signal, Slot

from core.dataset_writer import TrialInfo, discard_partial_trial, save_trial_bundle


class RecorderState(Enum):
    IDLE = auto()
    ARMED = auto()
    RECORDING = auto()
    SAVING = auto()


class RecorderError(Exception):
    """Raised for invalid state transitions or misuse of TrialRecorder."""


class TrialRecorder(QObject):
    """
    Consumes 8-channel EMG samples (already converted to microvolts) delivered
    on the GUI thread and buffers them per trial. Optionally accepts an audio
    array captured externally (by the DAQ panel / audio backend) for
    vocalized trials.

    Signals:
        state_changed(str): emitted whenever the state machine transitions.
            Value is the RecorderState name, e.g. "IDLE", "RECORDING".
        trial_saved(dict): emitted after a trial bundle is successfully
            written. Payload is the dict returned by save_trial_bundle
            (keys: "emg", "audio", "info" -> Path).
        trial_aborted(int): emitted with the trial_index of a discarded trial.
        error(str): emitted with a human-readable message if a transition or
            write fails.
    """

    state_changed = Signal(str)
    trial_saved = Signal(dict)
    trial_aborted = Signal(int)
    error = Signal(str)

    def __init__(
        self,
        session_dir: Path,
        subject_id: str,
        session_id: str,
        device_id: str,
        sample_rate_emg: int = 1000,
        num_channels: int = 8,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._session_dir = Path(session_dir)
        self._subject_id = subject_id
        self._session_id = session_id
        self._device_id = device_id
        self._sample_rate_emg = sample_rate_emg
        self._num_channels = num_channels

        self._state = RecorderState.IDLE
        self._next_trial_index = 0

        self._current_mode: Optional[str] = None
        self._current_prompt_text: Optional[str] = None
        self._current_notes: str = ""
        self._buffer: List[Sequence[float]] = []
        self._t_start_us: Optional[int] = None
        self._t_end_us: Optional[int] = None

    # ------------------------------------------------------------------ #
    # Public state accessors
    # ------------------------------------------------------------------ #

    @property
    def state(self) -> RecorderState:
        return self._state

    @property
    def next_trial_index(self) -> int:
        return self._next_trial_index

    def set_next_trial_index(self, index: int) -> None:
        """Override the auto-incrementing trial index, e.g. when resuming a
        session that already has trials 0..N-1 on disk."""
        if self._state != RecorderState.IDLE:
            raise RecorderError("cannot change trial index while a trial is in progress")
        self._next_trial_index = index

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #

    def _set_state(self, new_state: RecorderState) -> None:
        self._state = new_state
        self.state_changed.emit(new_state.name)

    def arm(self, mode: str, prompt_text: str, notes: str = "") -> None:
        """Prepare the next trial. Call this once the UI has the next prompt
        ready to display and before the user is allowed to press start."""
        if self._state != RecorderState.IDLE:
            raise RecorderError(f"arm() called while in state {self._state.name}, expected IDLE")
        if mode not in ("silent", "vocalized"):
            raise RecorderError(f"mode must be 'silent' or 'vocalized', got {mode!r}")

        self._current_mode = mode
        self._current_prompt_text = prompt_text
        self._current_notes = notes
        self._buffer = []
        self._t_start_us = None
        self._t_end_us = None
        self._set_state(RecorderState.ARMED)

    def start_trial(self) -> None:
        """Begin buffering samples for the armed trial. Call on the user's
        start keypress."""
        if self._state != RecorderState.ARMED:
            raise RecorderError(f"start_trial() called while in state {self._state.name}, expected ARMED")

        self._t_start_us = time.time_ns() // 1000
        self._set_state(RecorderState.RECORDING)

    def stop_trial(self, audio_array: Optional[np.ndarray] = None, sample_rate_audio: Optional[int] = None) -> None:
        """
        Finish buffering, assemble the trial bundle, and write it to disk.
        Call on the user's stop keypress.

        audio_array / sample_rate_audio must be provided for vocalized trials
        (captured by whatever audio backend the DAQ panel uses) and must be
        omitted for silent trials.
        """
        if self._state != RecorderState.RECORDING:
            raise RecorderError(f"stop_trial() called while in state {self._state.name}, expected RECORDING")

        self._t_end_us = time.time_ns() // 1000
        self._set_state(RecorderState.SAVING)

        try:
            if not self._buffer:
                raise RecorderError("no EMG samples were buffered during this trial")

            emg_array = np.asarray(self._buffer, dtype=np.float32)
            if emg_array.ndim != 2 or emg_array.shape[1] != self._num_channels:
                raise RecorderError(
                    f"buffered EMG has shape {emg_array.shape}, expected (T, {self._num_channels})"
                )

            trial_index = self._next_trial_index
            info = TrialInfo(
                subject_id=self._subject_id,
                session_id=self._session_id,
                trial_index=trial_index,
                mode=self._current_mode,
                prompt_text=self._current_prompt_text,
                sample_rate_emg=self._sample_rate_emg,
                num_channels=self._num_channels,
                timestamp_start_us=self._t_start_us,
                timestamp_end_us=self._t_end_us,
                device_id=self._device_id,
                sample_rate_audio=sample_rate_audio,
                notes=self._current_notes,
            )

            written = save_trial_bundle(
                session_dir=self._session_dir,
                emg_array=emg_array,
                info=info,
                audio_array=audio_array,
            )

            self._next_trial_index += 1
            self.trial_saved.emit(written)

        except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
            self.error.emit(str(exc))
            # Best-effort cleanup: don't leave partial files for this index.
            discard_partial_trial(self._session_dir, self._next_trial_index)

        finally:
            self._reset_trial_state()
            self._set_state(RecorderState.IDLE)

    def abort(self) -> None:
        """Discard the in-progress trial (ARMED or RECORDING) without writing
        anything. Safe to call from any state; a no-op from IDLE."""
        if self._state == RecorderState.IDLE:
            return

        aborted_index = self._next_trial_index
        discard_partial_trial(self._session_dir, aborted_index)
        self._reset_trial_state()
        self._set_state(RecorderState.IDLE)
        self.trial_aborted.emit(aborted_index)

    def _reset_trial_state(self) -> None:
        self._current_mode = None
        self._current_prompt_text = None
        self._current_notes = ""
        self._buffer = []
        self._t_start_us = None
        self._t_end_us = None

    # ------------------------------------------------------------------ #
    # Sample ingestion
    # ------------------------------------------------------------------ #

    @Slot(int, list)
    def on_sample_ready(self, timestamp_us: int, channels_uv: Sequence[float]) -> None:
        """
        Connect this slot to AcquisitionController's existing sample-delivery
        signal (already on the GUI thread). Only buffers while RECORDING;
        silently ignores samples in any other state so this can stay
        connected for the lifetime of the app without extra
        connect/disconnect bookkeeping around each trial.
        """
        if self._state != RecorderState.RECORDING:
            return
        if len(channels_uv) != self._num_channels:
            self.error.emit(
                f"received sample with {len(channels_uv)} channels, expected {self._num_channels}; dropping sample"
            )
            return
        self._buffer.append(tuple(channels_uv))
