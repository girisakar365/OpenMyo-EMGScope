from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QVBoxLayout, QWidget

from .acquisition import AcquisitionController
from .panels import ControlPanel, GlobalToolbar, ScopeStatusBar, ScopeToolbar, Sidebar
from .scope import ScopeWidget
from .state import AppState, ConnState


class MainWindow(QMainWindow):
    def __init__(self, use_hardware: bool = False):
        super().__init__()
        self.setWindowTitle("EMG-SCOPE v3.0 \u2014 OpenMyo")
        self.resize(1280, 800)

        self.app_state = AppState()
        self.scope = ScopeWidget(fs=1000.0)
        self.acquisition = AcquisitionController(self.app_state, self.scope.buffer, use_hardware=use_hardware)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.global_toolbar = GlobalToolbar(self.app_state)
        root.addWidget(self.global_toolbar)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        root.addWidget(body, stretch=1)

        self.sidebar = Sidebar(self.app_state)
        body_layout.addWidget(self.sidebar)

        scope_column = QWidget()
        scope_layout = QVBoxLayout(scope_column)
        scope_layout.setContentsMargins(0, 0, 0, 0)
        scope_layout.setSpacing(0)
        body_layout.addWidget(scope_column, stretch=1)

        self.scope_toolbar = ScopeToolbar(self.scope, self.app_state)
        scope_layout.addWidget(self.scope_toolbar)
        scope_layout.addWidget(self.scope, stretch=1)
        self.status_bar_widget = ScopeStatusBar(self.app_state)
        scope_layout.addWidget(self.status_bar_widget)

        self.control_panel = ControlPanel(self.app_state, self.scope, self.acquisition)
        body_layout.addWidget(self.control_panel)

        self._wire_shortcuts()

        # Start in a disconnected, idle state — the mock's DISCOVERING phase
        # resolves once ports are (re-)scanned.
        self.app_state.connection_changed.connect(
            lambda state, _: self.scope.set_connected(state == ConnState.CONNECTED)
        )
        self.app_state.set_connection(ConnState.DISCONNECTED)

    def _wire_shortcuts(self):
        QShortcut(QKeySequence("M"), self, activated=self.scope_toolbar.cycle_mode)
        QShortcut(QKeySequence("Space"), self, activated=self._toggle_recording)
        QShortcut(QKeySequence("C"), self, activated=self._toggle_connection)
        for i in range(1, 9):
            QShortcut(QKeySequence(str(i)), self, activated=lambda i=i: None)

    def _toggle_recording(self):
        if self.app_state.conn_state == ConnState.CONNECTED:
            self.app_state.set_recording(not self.app_state.recording)

    def _toggle_connection(self):
        self.control_panel._on_connect_clicked()

    def closeEvent(self, event):
        self.scope.stop_timers()
        self.acquisition.stop()
        super().closeEvent(event)
