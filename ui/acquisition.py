# ui/acquisition.py
from PySide6.QtCore import QObject, Slot

from core.serial_worker import SerialAcquisitionWorker
from core.simulator import SimulatedAcquisitionWorker
from ui.state import AppState


class AcquisitionController(QObject):
    def __init__(self, app_state: AppState, ring_buffer, use_hardware: bool, parent=None):
        super().__init__(parent)
        self._app_state = app_state
        self._ring_buffer = ring_buffer

        self._worker = (
            SerialAcquisitionWorker(baud=460800) if use_hardware
            else SimulatedAcquisitionWorker()
        )

        self._worker.state_changed.connect(self._on_state_changed)
        self._worker.sample_ready.connect(self._on_sample_ready)
        self._worker.packet_count.connect(self._app_state.set_packet_count)
        self._worker.error_occurred.connect(self._on_error)

    def start(self):
        self._worker.start_acquisition()

    def stop(self):
        self._worker.stop_acquisition()

    def set_port_and_baud(self, port: str | None, baud: int):
        is_hardware = port and port.lower() != "simulator"
        was_running = False
        
        if self._worker is not None:
            if getattr(self._worker, "_running", False):
                was_running = True
                self._worker.stop_acquisition()
            
            try:
                self._worker.state_changed.disconnect(self._on_state_changed)
                self._worker.sample_ready.disconnect(self._on_sample_ready)
                self._worker.packet_count.disconnect(self._app_state.set_packet_count)
                self._worker.error_occurred.disconnect(self._on_error)
            except (TypeError, RuntimeError):
                pass
                
        if is_hardware:
            self._worker = SerialAcquisitionWorker(baud=baud)
            self._worker.set_port_and_baud(port, baud)
        else:
            self._worker = SimulatedAcquisitionWorker()

        self._worker.state_changed.connect(self._on_state_changed)
        self._worker.sample_ready.connect(self._on_sample_ready)
        self._worker.packet_count.connect(self._app_state.set_packet_count)
        self._worker.error_occurred.connect(self._on_error)
        
        if was_running:
            self._worker.start_acquisition()

    # -- slots, always running on the UI thread (Qt marshals cross-thread
    #    signal emissions back onto the receiver's thread automatically) --

    def _on_state_changed(self, state: str):
        self._app_state.set_conn_state(state)

    @Slot(int, object)
    def _on_sample_ready(self, timestamp_us: int, channels: list[int]):
        self._ring_buffer.push(timestamp_us, channels)

    def _on_error(self, message: str):
        self._app_state.report_error(message)
