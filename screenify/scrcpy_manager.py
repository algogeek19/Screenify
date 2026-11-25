"""scrcpy executable discovery, settings, and per-device session management."""

from __future__ import annotations

import logging
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import QObject, QTimer, Signal

from screenify import config
from screenify.devices import Device, DeviceStatus

logger = logging.getLogger(__name__)

_FLAG_PATTERN = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]*)")


class SessionState(Enum):
    IDLE = "idle"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    FAILED = "failed"


@dataclass
class MirroringSettings:
    """Preferences applied when a new session starts."""

    preset: str = "Balanced"
    max_size: int | None = 1080
    max_fps: int | None = 60
    video_bit_rate: str | None = "8M"
    fullscreen: bool = False
    window_title: str = "Screenify Mirroring"
    stay_awake: bool = False
    turn_screen_off: bool = False
    audio_enabled: bool = False
    audio_source: str | None = None


PRESETS: dict[str, MirroringSettings] = {
    "Balanced": MirroringSettings(preset="Balanced"),
    "Performance": MirroringSettings(
        preset="Performance", max_size=720, max_fps=30, video_bit_rate="4M"
    ),
    "Quality": MirroringSettings(
        preset="Quality",
        max_size=None,
        max_fps=60,
        video_bit_rate="16M",
    ),
}


@dataclass(frozen=True)
class ScrcpyCapabilities:
    """Options advertised by the installed scrcpy executable."""

    version: str | None = None
    supported: frozenset[str] = frozenset()

    @property
    def audio_supported(self) -> bool:
        return "--audio" in self.supported or "--no-audio" in self.supported

    @property
    def audio_sources_supported(self) -> bool:
        return "--audio-source" in self.supported


def find_scrcpy() -> str | None:
    return shutil.which("scrcpy")


def is_scrcpy_available() -> bool:
    return find_scrcpy() is not None


def read_capabilities(scrcpy_path: str | None = None) -> ScrcpyCapabilities:
    """Read scrcpy version and supported flags from its own CLI help."""
    executable = scrcpy_path or find_scrcpy()
    if executable is None:
        return ScrcpyCapabilities()

    outputs: list[str] = []
    version: str | None = None
    for arguments in (["--version"], ["--help"]):
        try:
            result = subprocess.run(
                [executable, *arguments],
                capture_output=True,
                text=True,
                timeout=config.SCRCPY_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            logger.warning("Could not query scrcpy %s: %s", arguments[0], exc)
            continue
        outputs.extend((result.stdout or "", result.stderr or ""))
        if arguments == ["--version"] and (result.stdout or "").strip():
            version = (result.stdout or "").strip().splitlines()[0]

    supported = frozenset(_FLAG_PATTERN.findall("\n".join(outputs)))
    return ScrcpyCapabilities(version=version, supported=supported)


def build_scrcpy_arguments(
    serial: str,
    settings: MirroringSettings,
    capabilities: ScrcpyCapabilities,
) -> list[str]:
    """Build safe scrcpy arguments, omitting flags the installed version lacks."""
    arguments = ["--serial", serial]
    supported = capabilities.supported

    def add(flag: str, value: object | None = None) -> bool:
        if flag not in supported:
            return False
        arguments.append(flag)
        if value is not None:
            arguments.append(str(value))
        return True

    if settings.max_size:
        add("--max-size", settings.max_size)
    if settings.max_fps:
        add("--max-fps", settings.max_fps)
    if settings.video_bit_rate:
        if not add("--video-bit-rate", settings.video_bit_rate):
            add("--bit-rate", settings.video_bit_rate)
    if settings.fullscreen:
        add("--fullscreen")

    title = (settings.window_title or "").strip() or "Screenify Mirroring"
    if "--window-title" in supported:
        add("--window-title", f"{title} — {serial}")

    if settings.stay_awake:
        add("--stay-awake")
    if settings.turn_screen_off:
        add("--turn-screen-off")

    if settings.audio_enabled:
        if "--audio" in supported:
            add("--audio")
        if settings.audio_source and "--audio-source" in supported:
            add("--audio-source", settings.audio_source)
    else:
        add("--no-audio")

    return arguments


@dataclass
class Session:
    """Mutable state for one device's scrcpy process."""

    serial: str
    connection_type: str | None
    state: SessionState = SessionState.IDLE
    process: subprocess.Popen | None = None
    log_file: object | None = None
    started_at: float = 0.0
    error: str = ""
    exit_code: int | None = None


class ScrcpyManager(QObject):
    """Manage independent scrcpy processes without touching other instances."""

    session_changed = Signal(str)
    session_error = Signal(str, str)
    session_notice = Signal(str, str)

    def __init__(
        self,
        settings: MirroringSettings | None = None,
        *,
        scrcpy_path: str | None = None,
        startup_grace_ms: int = config.SCRCPY_STARTUP_GRACE_MS,
        poll_interval_ms: int = config.SCRCPY_POLL_INTERVAL_MS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings or MirroringSettings()
        self._scrcpy_path = scrcpy_path or find_scrcpy()
        self._capabilities = read_capabilities(self._scrcpy_path)
        self._startup_grace_ms = startup_grace_ms
        self._sessions: dict[str, Session] = {}

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(poll_interval_ms)
        self._poll_timer.timeout.connect(self._poll)
        self._poll_timer.start()

        logger.info(
            "scrcpy: %s (version: %s)",
            self._scrcpy_path or "not found",
            self._capabilities.version or "unknown",
        )
        if self._scrcpy_path is None:
            logger.warning(config.SCRCPY_INSTALL_HINT)

    @property
    def available(self) -> bool:
        return self._scrcpy_path is not None

    @property
    def capabilities(self) -> ScrcpyCapabilities:
        return self._capabilities

    def set_settings(self, settings: MirroringSettings) -> None:
        """Apply settings to sessions started from now on."""
        self.settings = settings
        logger.info("Mirroring settings updated (preset: %s)", settings.preset)

    def state(self, serial: str) -> SessionState:
        session = self._sessions.get(serial)
        return session.state if session else SessionState.IDLE

    def error(self, serial: str) -> str:
        session = self._sessions.get(serial)
        return session.error if session else ""

    def is_active(self, serial: str) -> bool:
        return self.state(serial) in {
            SessionState.STARTING,
            SessionState.RUNNING,
            SessionState.STOPPING,
        }

    def start(self, device: Device) -> bool:
        """Start scrcpy for one explicitly identified device."""
        serial = device.serial
        if self.is_active(serial):
            logger.info("Ignoring duplicate mirroring request for %s", serial)
            return False
        if device.status is not DeviceStatus.CONNECTED:
            self.session_error.emit(serial, "Device is not connected and authorized.")
            return False
        if self._scrcpy_path is None:
            self.session_error.emit(serial, config.SCRCPY_INSTALL_HINT)
            return False

        session = self._sessions.get(serial)
        if session is None:
            session = Session(serial=serial, connection_type=device.connection_type)
            self._sessions[serial] = session
        session.state = SessionState.STARTING
        session.error = ""
        session.exit_code = None

        arguments = build_scrcpy_arguments(serial, self.settings, self._capabilities)
        command = [self._scrcpy_path, *arguments]
        logger.info(
            "Starting scrcpy for %s (%s): %s",
            serial,
            device.connection_type or "unknown transport",
            command,
        )

        log_file = None
        try:
            log_file = tempfile.TemporaryFile(mode="w+b")
            process = subprocess.Popen(
                command,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except (OSError, ValueError) as exc:
            logger.exception("Could not start scrcpy for %s", serial)
            if log_file is not None:
                log_file.close()
            session.state = SessionState.FAILED
            session.error = str(exc)
            self.session_error.emit(serial, "Could not start scrcpy. Check the log for details.")
            self.session_changed.emit(serial)
            return False

        session.process = process
        session.log_file = log_file
        session.started_at = time.monotonic()
        self.session_changed.emit(serial)
        return True

    def stop(self, serial: str, *, reason: str = "manual") -> bool:
        """Stop only the session owned by this manager for ``serial``."""
        session = self._sessions.get(serial)
        if session is None or session.state in {
            SessionState.IDLE,
            SessionState.FAILED,
            SessionState.STOPPING,
        }:
            return True

        session.state = SessionState.STOPPING
        self.session_changed.emit(serial)
        process = session.process
        if process is not None:
            self._signal_process(process, signal.SIGTERM)
            try:
                code = process.wait(timeout=config.SCRCPY_STOP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                self._signal_process(process, signal.SIGKILL)
                try:
                    code = process.wait(timeout=config.SCRCPY_STOP_TIMEOUT_SECONDS)
                except subprocess.TimeoutExpired:
                    code = None
                    logger.warning("scrcpy process for %s did not exit after SIGKILL", serial)
            session.exit_code = code
            session.process = None
            logger.info(
                "Stopped scrcpy for %s (exit %s, reason: %s)", serial, code, reason
            )

        self._close_log(session)
        session.state = SessionState.IDLE
        self.session_changed.emit(serial)
        return True

    def restart(self, device: Device) -> bool:
        """Stop then start one session; other devices are unaffected."""
        self.stop(device.serial, reason="restart")
        return self.start(device)

    def handle_device_unavailable(self, serial: str, reason: str) -> None:
        """Stop a session when ADB reports its device gone or unusable."""
        if not self.is_active(serial):
            return
        logger.info("Stopping mirroring for %s: %s", serial, reason)
        self.stop(serial, reason=reason)
        self.session_notice.emit(serial, f"Mirroring stopped: {reason}")

    def shutdown(self) -> None:
        """Stop all managed sessions during application shutdown."""
        self._poll_timer.stop()
        for serial in list(self._sessions):
            self.stop(serial, reason="application shutdown")

    def _poll(self) -> None:
        now = time.monotonic()
        for serial, session in list(self._sessions.items()):
            process = session.process
            if process is None:
                continue

            code = process.poll()
            if code is not None:
                tail = self._tail_log(session)
                self._close_log(session)
                session.process = None
                session.exit_code = code
                if session.state is SessionState.STOPPING:
                    session.state = SessionState.IDLE
                else:
                    session.state = SessionState.FAILED
                    message = f"scrcpy exited unexpectedly (exit code {code})"
                    if tail:
                        message = f"{message}: {tail}"
                    session.error = message
                    logger.warning("scrcpy session %s failed: %s", serial, message)
                    self.session_error.emit(
                        serial, "Mirroring stopped unexpectedly. Click Retry to try again."
                    )
                self.session_changed.emit(serial)
                continue

            if (
                session.state is SessionState.STARTING
                and (now - session.started_at) * 1000 >= self._startup_grace_ms
            ):
                session.state = SessionState.RUNNING
                logger.info(
                    "scrcpy session for %s is running (process alive after %.1fs grace)",
                    serial,
                    self._startup_grace_ms / 1000,
                )
                self.session_changed.emit(serial)

    def _signal_process(self, process: subprocess.Popen, sig: int) -> None:
        """Signal only this session's process group, never an unrelated one."""
        pid = getattr(process, "pid", None)
        if pid:
            try:
                pgid = os.getpgid(pid)
                if pgid == pid:
                    os.killpg(pgid, sig)
                    return
            except (ProcessLookupError, PermissionError, OSError):
                pass
        try:
            if sig == signal.SIGTERM:
                process.terminate()
            else:
                process.kill()
        except (AttributeError, OSError):
            pass

    def _tail_log(self, session: Session) -> str:
        if session.log_file is None:
            return ""
        try:
            session.log_file.seek(0)
            data = session.log_file.read()[-4096:]
        except (AttributeError, OSError, ValueError):
            return ""
        lines = [
            line.strip()
            for line in data.decode("utf-8", errors="replace").splitlines()
            if line.strip()
        ]
        return " | ".join(lines[-3:])

    def _close_log(self, session: Session) -> None:
        if session.log_file is None:
            return
        try:
            session.log_file.close()
        except OSError:
            logger.warning("Could not close scrcpy log for %s", session.serial)
        session.log_file = None
