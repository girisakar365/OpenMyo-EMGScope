# OpenMyo DAQ Module — Audit & Implementation Spec

**Status:** Authoritative for the recording/DAQ subsystem only. Does not supersede `OPENMYO_BUILD_SPEC.md` or `OPENMYO_BACKEND_ARCHITECTURE.md` — it extends them with the trial-based recording pipeline described below. If any statement here conflicts with those documents on acquisition, DSP, or live-scope behavior, those documents win; this file only owns the recorder/dataset-writer/export path.

**Audience:** an implementing agent (human or LLM) picking this up cold, with no memory of the design conversation that produced it.

---

## 1. Purpose

OpenMyo's DAQ is being built for one specific, primary purpose: **collecting a Nepali-language silent-speech EMG dataset, methodologically modeled on Gaddy & Klein, "Digital Voicing of Silent Speech" (EMNLP 2020, arXiv:2010.02960)**, whose released dataset and code (`github.com/dgaddy/silent_speech`) define the reference data shape this project targets. This is not a general-purpose "record a scope trace" feature — it is a **trial-segmented data collection tool**: a subject reads or silently mouths a displayed Nepali prompt, EMG (and audio, for vocalized trials) is captured for that one utterance, and the result is saved as a self-contained trial bundle. A full session is many such trials in sequence.

Secondary goal: also support exporting collected data into other formats (BDF+, CSV) for interoperability with clinical/research tooling (MNE, EDFbrowser) or quick inspection — but these are **exports derived after recording**, never the format written live during acquisition.

---

## 2. Decision Log (why the format is what it is)

This section exists so nobody re-litigates the format choice without knowing why it was made.

| Option considered | Verdict | Reasoning |
|---|---|---|
| CSV as primary recording format | Rejected | 5–10× larger than binary, slow to write, no metadata. Fine as an export, bad as a recording format. |
| HDF5 as primary | Rejected | ~2× file bloat from unaccounted/chunking overhead per our own comparison table; slower sequential read than EDF/BDF for the "play back one continuous channel" access pattern the scope and offline DSP pipeline need. Earns its keep for genuinely heterogeneous multi-modal hierarchies, which this project doesn't have (yet). |
| BDF+ / EDF+ as primary | Rejected as *primary*, kept as *export* | Excellent for clinical/publication interoperability (MNE, EDFbrowser) and annotation support, but it optimizes for a use case (single continuous session file, tool-standard interop) that is secondary here. Initially recommended as primary before the Gaddy & Klein replication goal was clarified. |
| NumPy `.npy` + audio + JSON sidecar, per-trial, mirroring Gaddy & Klein exactly | **Adopted as primary** | The actual goal is pipeline-compatibility with an established, published silent-speech methodology so Nepali data can be dropped into (or lightly adapted from) their preprocessing/training code. Matching their exact per-trial layout — `{i}_emg.npy` shape `(T, 8)`, `{i}_audio.flac`, `{i}_info.json`, optional `{i}_button.npy` — is the point, not an efficiency tradeoff. Confirmed from their released dataset documentation (Zenodo record 4064409). |

**Key correction made mid-conversation:** npy was initially framed as a fast-but-non-standard internal format, worse than BDF+ for "real" recording. That framing was wrong for this project's actual goal. Efficiency was never the deciding factor — **pipeline and dataset-structure compatibility with the reference paper is.**

**Confirmed decisions (from user Q&A):**
- Trial start/stop is **software-driven only** (UI keypress), not a hardware trigger. No firmware/protocol changes needed; trial boundaries are host-side timestamps.
- Silent and vocalized recordings of the same prompt are **separate trial bundles** (two distinct `{i}` entries, each with its own `mode` field), not paired under one index. This matches the reference dataset's own convention.

---

## 3. Canonical File Format

### 3.1 Directory layout

```
dataset/
└── <subject_id>/
    └── <session_id>/
        ├── 0_emg.npy
        ├── 0_audio.flac        # present only if mode == "vocalized"
        ├── 0_info.json
        ├── 1_emg.npy
        ├── 1_audio.flac
        ├── 1_info.json
        └── ...
```

- `subject_id`: stable identifier per speaker, e.g. `subject_01`.
- `session_id`: one recording sitting, e.g. `session_2026-07-21_01`.
- `{i}`: zero-indexed trial number, unique within a session, monotonically increasing in recording order.

### 3.2 `{i}_emg.npy`

- `dtype=float32`, `shape=(T, 8)`.
- Values are **already converted to microvolts** (`raw_count * (3.3 / 4096) * 1e6`), not raw ADC counts — this conversion already exists in `ring_buffer.py` and must be applied once, at write time, rather than left for every downstream consumer to redo.
- `T` is variable per trial (utterance duration × 1 kHz sample rate); no padding, no fixed length.

### 3.3 `{i}_audio.flac`

- Present only for `mode: "vocalized"` trials.
- Mono, sample rate to be fixed by whatever mic/audio interface is used for collection (recommend 16 kHz or 44.1 kHz — pick one and keep it constant across the whole dataset; record the choice in `{i}_info.json`).

### 3.4 `{i}_info.json`

```json
{
  "subject_id": "subject_01",
  "session_id": "session_2026-07-21_01",
  "trial_index": 0,
  "mode": "silent",
  "prompt_text": "म आज विद्यालय जान्छु",
  "sample_rate_emg": 1000,
  "num_channels": 8,
  "channel_units": "uV",
  "sample_rate_audio": null,
  "timestamp_start_us": 1721548800123456,
  "timestamp_end_us": 1721548802456789,
  "duration_s": 2.333,
  "device_id": "esp32-openmyo-01",
  "notes": ""
}
```

- `mode`: `"silent"` or `"vocalized"` only.
- `sample_rate_audio`: `null` for silent trials, integer Hz for vocalized trials.
- `timestamp_start_us` / `timestamp_end_us`: host-side (not device-side) microsecond timestamps bounding the trial, used for EMG/audio sync validation.
- Every field in this schema is mandatory in the writer; do not silently omit fields on missing data — write `null` explicitly so downstream loaders don't need defensive `.get()` calls with guessed defaults.

### 3.5 Optional `{i}_button.npy`

Not used under the current confirmed decision (software-driven trials only). Left documented for parity with the reference dataset in case a hardware trigger is added later — do not implement now.

---

## 4. Export Formats (secondary, derived, non-live)

These operate **only on already-saved trial bundles** — never inside the acquisition/recording hot path.

- **BDF+ export**: concatenate all trials in a session into one continuous annotated BDF+ file. Each trial becomes one annotation marking onset, `mode`, and `prompt_text`. Intended consumer: MNE, EDFbrowser, any collaborator who wants standard biosignal tooling instead of raw numpy.
- **CSV export**: single-trial conversion of one `{i}_emg.npy` to CSV for quick pandas/Excel inspection. Not intended for bulk dataset export.

Both are implemented as standalone functions in `core/export/`, callable from a UI action or CLI, never invoked automatically during recording.

---

## 5. Module Responsibilities

| Module | Responsibility | Notes |
|---|---|---|
| `core/recorder.py` (`TrialRecorder`) | Owns the trial state machine, subscribes to live EMG samples, buffers a trial's data, triggers audio capture for vocalized trials, hands finished trial data to the writer. | Must not touch disk directly — delegates to `dataset_writer.py`. |
| `core/dataset_writer.py` | Pure I/O: given a trial's buffered EMG array, optional audio array, and metadata dict, writes the three files per the schema in §3. Independently unit-testable with no Qt/audio dependencies. | Fits existing v1 test scope (parser tests, DSP unit tests, no UI automation) — this module is exactly that kind of pure-function target. |
| `core/export/to_bdf.py` | Concatenates a session's saved trial bundles into one annotated BDF+ file. | Reads only from already-saved npy/json; never called during live recording. |
| `core/export/to_csv.py` | Converts a single trial's `.npy` to `.csv`. | Same — post-hoc only. |
| `ui/panels/daq_panel.py` | Displays the current Nepali prompt, mode indicator, trial counter/progress, and binds keyboard shortcuts for arm/start/stop. | Must not reuse the existing `Space` = live-scope-recording-toggle binding without a decision — this remains an **open item**, see §7. |

---

## 6. Trial State Machine

```
IDLE → ARMED → RECORDING → SAVING → IDLE
```

- **IDLE**: prompt is displayed; recorder is not buffering.
- **IDLE → ARMED**: agent/UI loads the next prompt from the prompt corpus and marks the trial ready. (Optional state — can be merged with IDLE if no separate "get ready" UI beat is needed.)
- **ARMED → RECORDING**: on start keypress, capture `timestamp_start_us`; begin appending incoming EMG samples to a trial-scoped buffer (in addition to, not instead of, the live scope's `RingBuffer` path); if `mode == "vocalized"`, start audio capture concurrently.
- **RECORDING → SAVING**: on stop keypress, capture `timestamp_end_us`; stop audio capture; hand the buffered EMG array (+ audio array if present) + metadata to `dataset_writer.save_trial_bundle(...)`.
- **SAVING → IDLE**: on successful write, increment trial index, advance to the next prompt, re-enter IDLE.
- **Any state → IDLE (abort)**: an explicit abort/cancel path must exist that discards the in-progress buffer without writing a partial trial bundle. A trial that is started and aborted must never leave a half-written `{i}_*` file on disk.

---

## 7. Open Decisions (must be resolved before/while implementing the UI layer)

1. **Keybinding conflict**: `main_window.py` currently binds `Space` to toggle live-scope recording. The DAQ trial recorder needs its own start/stop bindings. Decide whether DAQ recording is a distinct UI mode/screen from the free-running scope view (recommended), or whether they share a binding namespace. This was raised and left unresolved in the design conversation — resolve explicitly, do not assume.
2. **Audio backend**: not yet chosen. `sounddevice` or `pyaudio` are the two realistic options for synchronized audio capture alongside the EMG stream; pick one and document it in `requirements.txt` before implementing `TrialRecorder`'s audio path.
3. **Prompt corpus format**: this spec assumes a `prompts_ne.json` (or similar) file supplies the ordered list of Nepali prompts per subject/session, but its exact schema has not been specified yet. Define it before wiring `daq_panel.py`.

---

## 8. Implementation Instructions (for the implementing agent)

Follow this order; do not skip ahead to UI work before the writer is tested.

1. Implement `core/dataset_writer.py` first, as a pure function module with zero Qt/audio dependencies. Write it to be independently callable and testable: `save_trial_bundle(session_dir: Path, trial_index: int, emg_array: np.ndarray, audio_array: np.ndarray | None, info: dict) -> dict[str, Path]`.
2. Write unit tests for the writer before anything else touches it: correct file names, correct `.npy` dtype/shape, correct JSON keys present (including explicit `null`s), correct behavior when `audio_array is None` (silent trial — no `.flac` written).
3. Implement `core/recorder.py`'s `TrialRecorder` as a `QObject` (not `QThread` — it does not need its own thread; it consumes signals already marshalled onto the GUI thread by `AcquisitionController`, per `OPENMYO_BACKEND_ARCHITECTURE.md`/`project_architecture.md`). Connect it to `AcquisitionController`'s existing sample-delivery signal rather than duplicating a serial/simulator connection.
4. Implement the abort path and test it explicitly: start a trial, abort mid-recording, assert no files were written.
5. Only after 1–4 are working and tested, build `ui/panels/daq_panel.py` and resolve the two open decisions in §7 with the user before wiring keybindings.
6. Implement `core/export/to_csv.py` (simple) before `core/export/to_bdf.py` (more involved — requires `pyedflib` or equivalent and correct annotation placement from each trial's `timestamp_start_us`/`prompt_text`/`mode`).
7. Do not implement `{i}_button.npy` support — it's explicitly out of scope per the confirmed software-only-trigger decision in §2.

---

## 9. Testing Scope (extends existing v1 test policy)

Consistent with the project's existing v1 testing scope (DSP numeric unit tests, parser tests, one end-to-end integration smoke test, no UI automation):

- `dataset_writer.py`: full unit test coverage, no Qt required.
- `recorder.py` state machine: unit-testable by feeding synthetic sample batches directly into `TrialRecorder`'s slot and asserting state transitions + buffer contents, without needing a real serial/simulator worker.
- One integration smoke test: simulator → `AcquisitionController` → `TrialRecorder` → `dataset_writer` → assert a valid trial bundle lands on disk with correct shape/schema. No UI automation.
