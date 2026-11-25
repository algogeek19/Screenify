"""Background ADB discovery with Qt signal-based reporting."""

from __future__ import annotations

import logging

from PySide6.QtCore import QMetaObject, QThread, QTimer, Qt, Signal, Slot

from screenify import config
from screenify.adb import AdbError
from screenify.devices import Device, get_devices

logger = logging.getLogger(__name__)


class DiscoveryWorker(QThread):
    """One managed thread that periodically discovers devices.

    Signals:
        results_ready: sequence number, discovered devices, error message.
        busy_changed: whether a discovery cycle is in progress.
    """

    results_ready = Signal(int, object, str)
    busy_changed = Signal(bool)

    def __init__(self, interval_ms: int = config.REFRESH_INTERVAL_MS) -> None:
        super().__init__()
        # A QThread object belongs to its creating thread by default; move it so
        # its slots and timers actually run in the managed worker thread.
        self.moveToThread(self)
        self._interval_ms = interval_ms
        self._timer: QTimer | None = None
        self._metadata_cache: dict[str, dict[str, str | None]] = {}
        self._sequence = 0
        self._refresh_pending = False

    def run(self) -> None:
        self._timer = QTimer()
        self._timer.setInterval(self._interval_ms)
        self._timer.timeout.connect(self._discover)
        self._timer.start()
        self._discover()
        self.exec()
        self._timer.stop()
        logger.debug("Discovery worker stopped")

    def request_refresh(self) -> None:
        """Queue one refresh from the GUI without starting another thread."""
        if self._refresh_pending:
            return
        self._refresh_pending = True
        QMetaObject.invokeMethod(self, "_discover", Qt.ConnectionType.QueuedConnection)

    def stop(self) -> None:
        """Stop the timer and leave the thread cleanly."""
        if not self.isRunning():
            return
        QMetaObject.invokeMethod(self, "_stop", Qt.ConnectionType.QueuedConnection)
        if not self.wait(15000):
            logger.warning("Discovery worker did not stop within 15 seconds")

    @Slot()
    def _discover(self) -> None:
        self._refresh_pending = False
        self._sequence += 1
        sequence = self._sequence
        self.busy_changed.emit(True)
        try:
            devices: list[Device] = get_devices(metadata_cache=self._metadata_cache)
        except AdbError as exc:
            self.results_ready.emit(sequence, [], str(exc))
        except Exception as exc:
            logger.exception("Unexpected device discovery failure")
            self.results_ready.emit(sequence, [], f"Discovery failed: {exc}")
        else:
            self.results_ready.emit(sequence, devices, "")
        finally:
            self.busy_changed.emit(False)

    @Slot()
    def _stop(self) -> None:
        if self._timer is not None:
            self._timer.stop()
        self.quit()
