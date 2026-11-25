"""Compact card representing one ADB-reported device."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from screenify import config
from screenify.devices import Device, DeviceStatus
from screenify.scrcpy_manager import SessionState
from ui.styles import COLORS, STATUS_COLORS


def _detail_row(name: str) -> tuple[QWidget, QLabel]:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)

    name_label = QLabel(name)
    name_label.setObjectName("deviceDetail")
    name_label.setMinimumWidth(86)

    value_label = QLabel()
    value_label.setObjectName("deviceDetail")
    value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    layout.addWidget(name_label)
    layout.addWidget(value_label, 1)
    return row, value_label


class DeviceCard(QFrame):
    """Displays confirmed device details and controls one mirroring session."""

    mirror_requested = Signal(str)
    stop_requested = Signal(str)
    restart_requested = Signal(str)

    def __init__(self, device: Device, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("deviceCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._serial = device.serial

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(7)

        header = QHBoxLayout()
        self._title = QLabel()
        self._title.setObjectName("deviceTitle")
        self._status = QLabel()
        self._status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._title, 1)
        header.addWidget(self._status)

        self._serial_row, self._serial_value = _detail_row("Serial")
        self._manufacturer_row, self._manufacturer_value = _detail_row("Manufacturer")
        self._connection_row, self._connection_value = _detail_row("Connection")

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self._mirror_button = QPushButton("Mirror Screen")
        self._mirror_button.setObjectName("mirrorButton")
        self._mirror_button.clicked.connect(
            lambda: self.mirror_requested.emit(self._serial)
        )
        self._stop_button = QPushButton("Stop")
        self._stop_button.setObjectName("secondaryButton")
        self._stop_button.clicked.connect(lambda: self.stop_requested.emit(self._serial))
        self._restart_button = QPushButton("Restart")
        self._restart_button.setObjectName("secondaryButton")
        self._restart_button.clicked.connect(
            lambda: self.restart_requested.emit(self._serial)
        )
        self._mirroring_label = QLabel("Mirroring")
        self._mirroring_label.setObjectName("mirroringLabel")
        actions.addWidget(self._mirror_button)
        actions.addWidget(self._stop_button)
        actions.addWidget(self._restart_button)
        actions.addWidget(self._mirroring_label)
        actions.addStretch(1)

        self._hint = QLabel()
        self._hint.setObjectName("deviceDetail")
        self._hint.setWordWrap(True)

        layout.addLayout(header)
        layout.addWidget(self._serial_row)
        layout.addWidget(self._manufacturer_row)
        layout.addWidget(self._connection_row)
        layout.addLayout(actions)
        layout.addWidget(self._hint)

        self.update_device(device)

    def update_device(
        self,
        device: Device,
        *,
        session_state: SessionState = SessionState.IDLE,
        scrcpy_available: bool = True,
        session_error: str = "",
    ) -> None:
        self._serial = device.serial
        self._title.setText(device.model or device.serial)
        self._serial_value.setText(device.serial)

        status = device.status
        status_text = (
            status.label
            if status is not DeviceStatus.UNKNOWN
            else f"Unknown ({device.state})"
        )
        self._status.setText(status_text)
        self._status.setStyleSheet(
            f"color: {STATUS_COLORS[status]};"
            f"background-color: {COLORS['surface_alt']};"
            "border-radius: 6px; padding: 2px 8px;"
        )

        manufacturer = device.manufacturer
        self._manufacturer_value.setText(manufacturer or "")
        self._manufacturer_row.setVisible(bool(manufacturer))

        connection = device.connection_type
        self._connection_value.setText(connection or "")
        self._connection_row.setVisible(bool(connection))

        details = [f"ADB state: {device.state}"]
        if device.product:
            details.append(f"Product: {device.product}")
        if device.device_id:
            details.append(f"Device ID: {device.device_id}")
        if device.transport_id:
            details.append(f"Transport ID: {device.transport_id}")
        self.setToolTip("\n".join(details))

        self._update_actions(device, session_state, scrcpy_available)
        self._update_hint(device, session_state, scrcpy_available, session_error)

    def _update_actions(
        self,
        device: Device,
        session_state: SessionState,
        scrcpy_available: bool,
    ) -> None:
        can_mirror = device.status is DeviceStatus.CONNECTED and scrcpy_available
        self._mirror_button.setVisible(session_state is not SessionState.RUNNING)
        self._mirroring_label.setVisible(session_state is SessionState.RUNNING)
        self._stop_button.setVisible(
            session_state in {SessionState.STARTING, SessionState.RUNNING}
        )
        self._restart_button.setVisible(session_state is SessionState.RUNNING)

        if session_state is SessionState.STARTING:
            text, enabled = "Starting…", False
        elif session_state is SessionState.STOPPING:
            text, enabled = "Stopping…", False
        elif session_state is SessionState.FAILED:
            text, enabled = "Retry", can_mirror
        else:
            text, enabled = "Mirror Screen", can_mirror

        self._mirror_button.setText(text)
        self._mirror_button.setEnabled(enabled)
        if enabled:
            tooltip = ""
        elif device.status is DeviceStatus.UNAUTHORIZED:
            tooltip = "Approve USB debugging on your phone first"
        elif device.status is DeviceStatus.OFFLINE:
            tooltip = "Reconnect the device to mirror its screen"
        elif not scrcpy_available:
            tooltip = config.SCRCPY_INSTALL_HINT
        else:
            tooltip = "Mirroring is already in progress"
        self._mirror_button.setToolTip(tooltip)

    def _update_hint(
        self,
        device: Device,
        session_state: SessionState,
        scrcpy_available: bool,
        session_error: str,
    ) -> None:
        hint = ""
        if device.status is DeviceStatus.UNAUTHORIZED:
            hint = "Authorization required — approve the prompt on your phone."
        elif device.status is DeviceStatus.OFFLINE:
            hint = "Device offline — reconnect it to mirror."
        elif not scrcpy_available:
            hint = config.SCRCPY_INSTALL_HINT
        elif session_state is SessionState.FAILED:
            hint = session_error or "Mirroring failed. Click Retry to try again."
        elif session_state is SessionState.STARTING:
            hint = "Starting scrcpy…"

        self._hint.setText(hint[:200])
        self._hint.setVisible(bool(hint))
