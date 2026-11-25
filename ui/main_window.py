"""Main Screenify window: device discovery and mirroring controls."""

from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from screenify import config
from screenify.adb import is_adb_available
from screenify.devices import Device, DeviceStatus
from screenify.scrcpy_manager import ScrcpyManager
from screenify.workers import DiscoveryWorker
from ui.device_card import DeviceCard
from ui.settings_dialog import MirroringSettingsDialog
from ui.styles import COLORS

AUTH_MESSAGE = (
    "Authorization required\n"
    "Unlock your Android phone and approve the USB debugging authorization request."
)


class MainWindow(QMainWindow):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards: dict[str, DeviceCard] = {}
        self._devices: dict[str, Device] = {}
        self._session_errors: dict[str, str] = {}
        self._last_sequence = 0
        self._adb_available = is_adb_available()
        self._adb_status_text = "ADB: checking"
        self._worker = DiscoveryWorker()
        self._manager = ScrcpyManager()

        self.setWindowTitle(config.APP_NAME)
        self.setMinimumSize(600, 460)
        self.resize(760, 560)

        central = QWidget()
        central.setObjectName("centralWidget")
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 18, 24, 14)
        root.setSpacing(18)
        root.addWidget(self._build_header())
        root.addWidget(self._build_content(), 1)
        root.addWidget(self._build_footer())
        self.setCentralWidget(central)

        self._worker.results_ready.connect(self._on_results)
        self._worker.busy_changed.connect(self._set_busy)
        self._manager.session_changed.connect(self._on_session_changed)
        self._manager.session_error.connect(self._on_session_error)
        self._manager.session_notice.connect(self._on_session_notice)
        self._update_adb_status(self._adb_available, "")
        self._worker.start()

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)

        brand = QLabel(config.APP_NAME)
        brand.setObjectName("brand")

        self._header_dot = QLabel()
        self._header_dot.setObjectName("statusDot")
        self._header_dot.setFixedSize(8, 8)
        self._header_status = QLabel()
        self._header_status.setObjectName("subtitle")

        status_layout = QHBoxLayout()
        status_layout.setSpacing(8)
        status_layout.addWidget(self._header_dot)
        status_layout.addWidget(self._header_status)

        layout.addWidget(brand)
        layout.addStretch(1)
        layout.addLayout(status_layout)
        return header

    def _build_content(self) -> QWidget:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        heading_row = QHBoxLayout()
        heading_column = QVBoxLayout()
        heading_column.setSpacing(4)

        heading = QLabel("Your Devices")
        heading.setObjectName("heading")
        subtitle = QLabel("Connect an Android device using USB or Wi-Fi to get started.")
        subtitle.setObjectName("subtitle")
        heading_column.addWidget(heading)
        heading_column.addWidget(subtitle)

        self._refresh_button = QPushButton("Refresh Devices")
        self._refresh_button.clicked.connect(self._worker.request_refresh)
        self._refresh_button.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )

        heading_row.addLayout(heading_column, 1)
        heading_row.addWidget(self._refresh_button, 0, Qt.AlignmentFlag.AlignTop)

        self._error_label = QLabel()
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()

        self._auth_label = QLabel(AUTH_MESSAGE)
        self._auth_label.setObjectName("authLabel")
        self._auth_label.setWordWrap(True)
        self._auth_label.hide()

        self._session_label = QLabel()
        self._session_label.setObjectName("mirrorLabel")
        self._session_label.setWordWrap(True)
        self._session_label.hide()

        self._content_stack = QStackedWidget()
        self._content_stack.addWidget(self._build_empty_state())
        self._content_stack.addWidget(self._build_device_scroll())
        self._content_stack.setCurrentWidget(self._empty_state)

        layout.addLayout(heading_row)
        layout.addWidget(self._error_label)
        layout.addWidget(self._auth_label)
        layout.addWidget(self._session_label)
        layout.addWidget(self._content_stack, 1)
        return content

    def _build_empty_state(self) -> QFrame:
        self._empty_state = QFrame()
        self._empty_state.setObjectName("emptyState")
        layout = QVBoxLayout(self._empty_state)
        layout.setContentsMargins(24, 36, 24, 36)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        title = QLabel("No Android devices detected")
        title.setObjectName("emptyTitle")
        description = QLabel("Connect your phone using USB and enable USB debugging.")
        description.setObjectName("emptyDescription")
        description.setWordWrap(True)
        description.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        self._empty_refresh_button = QPushButton("Refresh Devices")
        self._empty_refresh_button.clicked.connect(self._worker.request_refresh)
        self._empty_refresh_button.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addSpacing(6)
        layout.addWidget(self._empty_refresh_button, 0, Qt.AlignmentFlag.AlignHCenter)
        return self._empty_state

    def _build_device_scroll(self) -> QScrollArea:
        self._devices_widget = QWidget()
        self._cards_layout = QVBoxLayout(self._devices_widget)
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        self._cards_layout.setSpacing(10)
        self._cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._device_scroll = QScrollArea()
        self._device_scroll.setObjectName("deviceScroll")
        self._device_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._device_scroll.setWidgetResizable(True)
        self._device_scroll.setWidget(self._devices_widget)
        return self._device_scroll

    def _build_footer(self) -> QFrame:
        footer = QFrame()
        footer.setObjectName("footer")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self._footer_status = QLabel()
        self._footer_status.setObjectName("footerText")
        self._settings_button = QPushButton("Mirroring settings")
        self._settings_button.setObjectName("secondaryButton")
        self._settings_button.clicked.connect(self._open_settings)

        version = QLabel(f"Screenify {config.APP_VERSION}")
        version.setObjectName("footerText")
        version.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self._footer_status)
        layout.addStretch(1)
        layout.addWidget(self._settings_button)
        layout.addWidget(version)
        return footer

    @Slot(bool)
    def _set_busy(self, busy: bool) -> None:
        text = "Refreshing…" if busy else "Refresh Devices"
        for button in (self._refresh_button, self._empty_refresh_button):
            button.setText(text)
            button.setEnabled(not busy)

    @Slot(int, object, str)
    def _on_results(self, sequence: int, devices: list[Device], error: str) -> None:
        if sequence < self._last_sequence:
            return
        self._last_sequence = sequence

        self._error_label.setText(error)
        self._error_label.setVisible(bool(error))
        self._adb_available = is_adb_available()
        self._update_adb_status(self._adb_available, error)

        self._devices = {device.serial: device for device in devices}
        for serial in set(self._cards) | set(self._devices):
            device = self._devices.get(serial)
            if device is None:
                self._manager.handle_device_unavailable(serial, "device disconnected")
            elif (
                device.status is not DeviceStatus.CONNECTED
                and self._manager.is_active(serial)
            ):
                self._manager.handle_device_unavailable(
                    serial, f"device {device.status.label.lower()}"
                )

        self._sync_cards(devices)
        self._auth_label.setVisible(
            any(device.status is DeviceStatus.UNAUTHORIZED for device in devices)
        )

    def _sync_cards(self, devices: list[Device]) -> None:
        active_serials = {device.serial for device in devices}
        for serial, card in list(self._cards.items()):
            if serial not in active_serials:
                self._cards_layout.removeWidget(card)
                card.setParent(None)
                card.deleteLater()
                del self._cards[serial]

        for device in devices:
            card = self._cards.get(device.serial)
            if card is None:
                card = DeviceCard(device)
                card.mirror_requested.connect(self._start_mirroring)
                card.stop_requested.connect(self._stop_mirroring)
                card.restart_requested.connect(self._restart_mirroring)
                self._cards[device.serial] = card
                self._cards_layout.addWidget(card)
            self._refresh_card(device.serial)

        self._devices_widget.adjustSize()
        target = self._device_scroll if devices else self._empty_state
        self._content_stack.setCurrentWidget(target)

    def _refresh_card(self, serial: str) -> None:
        card = self._cards.get(serial)
        device = self._devices.get(serial)
        if card is None or device is None:
            return
        card.update_device(
            device,
            session_state=self._manager.state(serial),
            scrcpy_available=self._manager.available,
            session_error=self._session_errors.get(serial, ""),
        )

    @Slot(str)
    def _start_mirroring(self, serial: str) -> None:
        device = self._devices.get(serial)
        if device is None:
            return
        self._session_errors.pop(serial, None)
        self._session_label.hide()
        self._manager.start(device)

    @Slot(str)
    def _stop_mirroring(self, serial: str) -> None:
        self._manager.stop(serial)

    @Slot(str)
    def _restart_mirroring(self, serial: str) -> None:
        device = self._devices.get(serial)
        if device is not None:
            self._session_errors.pop(serial, None)
            self._session_label.hide()
            self._manager.restart(device)

    @Slot(str)
    def _on_session_changed(self, serial: str) -> None:
        self._refresh_card(serial)

    @Slot(str, str)
    def _on_session_error(self, serial: str, message: str) -> None:
        self._session_errors[serial] = message
        self._session_label.setText(message)
        self._session_label.setVisible(True)
        self._refresh_card(serial)

    @Slot(str, str)
    def _on_session_notice(self, serial: str, message: str) -> None:
        self._session_label.setText(message)
        self._session_label.setVisible(True)
        self._refresh_card(serial)

    @Slot()
    def _open_settings(self) -> None:
        dialog = MirroringSettingsDialog(
            self._manager.settings, self._manager.capabilities, self
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._manager.set_settings(dialog.values())

    def _update_adb_status(self, available: bool, error: str) -> None:
        lowered = error.lower()
        if not available or "not found" in lowered:
            text = "ADB not found"
            color = COLORS["error"]
        elif error:
            text = "ADB error"
            color = COLORS["warning"]
        else:
            text = "ADB available"
            color = COLORS["success"]

        if error and not available:
            detail = error.splitlines()[0][:80]
            text = f"{text} — {detail}"

        self._adb_status_text = f"ADB: {text}"
        self._header_status.setText(text)
        self._header_dot.setStyleSheet(
            f"background-color: {color}; border-radius: 4px;"
        )
        self._update_footer()

    def _update_footer(self) -> None:
        scrcpy_text = "available" if self._manager.available else "not installed"
        self._footer_status.setText(f"{self._adb_status_text}  |  scrcpy: {scrcpy_text}")
        self._footer_status.setToolTip(
            "" if self._manager.available else config.SCRCPY_INSTALL_HINT
        )

    def closeEvent(self, event) -> None:  # noqa: ANN001 - Qt signature
        self._manager.shutdown()
        self._worker.stop()
        super().closeEvent(event)
