"""
core — EMG-SCOPE backend package.

Everything here is UI-agnostic. Submodules:

    constants.py        ADC reference constants shared across acquisition & DSP.
    port_detect.py      Arduino-IDE-style serial port ranking for the connect panel.
    protocol.py         Frame parser for the ESP32 binary packet format.
    serial_worker.py    QThread-based hardware acquisition worker.
    simulator.py        Synthetic EMG worker that mirrors serial_worker's signal API.
    recorder.py         TrialRecorder — trial-based state machine for DAQ recording.
    dataset_writer.py   Pure I/O: writes per-trial .npy / .flac / .json bundles to disk.
    export/             Post-hoc export utilities (to_csv, to_bdf) for saved sessions.

`ui/acquisition.py`'s AcquisitionController is the only place that should
import from `core` directly; nothing in `core` imports from `ui`.
"""
