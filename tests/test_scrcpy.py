"""Tests for scrcpy discovery, settings, and session management."""

from __future__ import annotations

import os
import signal
import subprocess
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QCoreApplication

from screenify.devices import Device
from screenify.scrcpy_manager import (
    MirroringSettings,
    ScrcpyCapabilities,
    ScrcpyManager,
    SessionState,
    build_scrcpy_arguments,
    find_scrcpy,
    is_scrcpy_available,
    read_capabilities,
)

CAPABILITIES = ScrcpyCapabilities(
    version="scrcpy 2.4",
    supported=frozenset(
        {
            "--serial",
            "--max-size",
            "--max-fps",
            "--video-bit-rate",
            "--window-title",
            "--fullscreen",
            "--stay-awake",
            "--turn-screen-off",
            "--no-audio",
            "--audio",
            "--audio-source",
        }
    ),
)


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


@pytest.fixture
def manager(qapp):  # noqa: ARG001 - fixture requires QCoreApplication
    with patch("screenify.scrcpy_manager.read_capabilities", return_value=CAPABILITIES):
        instance = ScrcpyManager(
            scrcpy_path="/usr/bin/scrcpy",
            startup_grace_ms=0,
            poll_interval_ms=10000,
        )
    yield instance
    instance.shutdown()


def _device(serial: str = "TEST123", state: str = "device") -> Device:
    return Device(serial=serial, state=state, model="Pixel_8")


def _process() -> MagicMock:
    process = MagicMock()
    process.pid = 4242
    process.poll.return_value = None
    process.wait.return_value = 0
    return process


def test_find_scrcpy_uses_path_lookup() -> None:
    with patch("screenify.scrcpy_manager.shutil.which", return_value="/usr/bin/scrcpy"):
        assert find_scrcpy() == "/usr/bin/scrcpy"
    with patch("screenify.scrcpy_manager.find_scrcpy", return_value=None):
        assert is_scrcpy_available() is False


def test_scrcpy_version_detection() -> None:
    version = subprocess.CompletedProcess([], 0, "scrcpy 2.4\n", "")
    help_text = subprocess.CompletedProcess(
        [], 1, "", "Usage: scrcpy [--serial SERIAL] [--max-size SIZE]\n"
    )
    with (
        patch("screenify.scrcpy_manager.find_scrcpy", return_value="/usr/bin/scrcpy"),
        patch("screenify.scrcpy_manager.subprocess.run", side_effect=[version, help_text]),
    ):
        capabilities = read_capabilities()

    assert capabilities.version == "scrcpy 2.4"
    assert "--serial" in capabilities.supported
    assert "--max-size" in capabilities.supported


def test_missing_scrcpy_dependency(qapp) -> None:  # noqa: ARG001
    with (
        patch("screenify.scrcpy_manager.find_scrcpy", return_value=None),
        patch(
            "screenify.scrcpy_manager.read_capabilities",
            return_value=ScrcpyCapabilities(),
        ),
    ):
        instance = ScrcpyManager(startup_grace_ms=0)
    errors: list[tuple[str, str]] = []
    instance.session_error.connect(lambda serial, message: errors.append((serial, message)))

    with patch("screenify.scrcpy_manager.subprocess.Popen") as popen:
        assert instance.start(_device()) is False

    assert instance.available is False
    assert "sudo pacman -S scrcpy" in errors[0][1]
    popen.assert_not_called()
    instance.shutdown()


def test_successful_launch_uses_explicit_serial(manager) -> None:
    process = _process()
    with patch("screenify.scrcpy_manager.subprocess.Popen", return_value=process) as popen:
        assert manager.start(_device("USB123")) is True

    command = popen.call_args.args[0]
    assert command[0] == "/usr/bin/scrcpy"
    assert command[1:3] == ["--serial", "USB123"]
    assert manager.state("USB123") is SessionState.STARTING
    manager._poll()
    assert manager.state("USB123") is SessionState.RUNNING


def test_failed_process_launch_is_reported(manager) -> None:
    errors: list[tuple[str, str]] = []
    manager.session_error.connect(lambda serial, message: errors.append((serial, message)))
    with patch("screenify.scrcpy_manager.subprocess.Popen", side_effect=OSError("no exec")):
        assert manager.start(_device()) is False

    assert manager.state("TEST123") is SessionState.FAILED
    assert errors and "Could not start scrcpy" in errors[0][1]


def test_multiple_device_sessions_are_independent(manager) -> None:
    processes = {"A": _process(), "B": _process()}
    with patch(
        "screenify.scrcpy_manager.subprocess.Popen",
        side_effect=lambda command, **kwargs: processes[command[2]],
    ):
        assert manager.start(_device("A")) is True
        assert manager.start(_device("B")) is True
    manager._poll()

    assert manager.state("A") is SessionState.RUNNING
    assert manager.state("B") is SessionState.RUNNING

    with (
        patch("screenify.scrcpy_manager.os.getpgid", return_value=4242),
        patch("screenify.scrcpy_manager.os.killpg"),
    ):
        manager.stop("A")

    assert manager.state("A") is SessionState.IDLE
    assert manager.state("B") is SessionState.RUNNING


def test_duplicate_session_is_prevented(manager) -> None:
    with patch("screenify.scrcpy_manager.subprocess.Popen", return_value=_process()) as popen:
        assert manager.start(_device()) is True
        manager._poll()
        assert manager.start(_device()) is False

    assert popen.call_count == 1
    assert manager.state("TEST123") is SessionState.RUNNING


def test_session_stop(manager) -> None:
    process = _process()
    with patch("screenify.scrcpy_manager.subprocess.Popen", return_value=process):
        manager.start(_device())
        manager._poll()

    with (
        patch("screenify.scrcpy_manager.os.getpgid", return_value=4242),
        patch("screenify.scrcpy_manager.os.killpg") as killpg,
    ):
        assert manager.stop("TEST123") is True

    killpg.assert_called_with(4242, signal.SIGTERM)
    process.wait.assert_called()
    assert manager.state("TEST123") is SessionState.IDLE


def test_session_restart(manager) -> None:
    with patch(
        "screenify.scrcpy_manager.subprocess.Popen", return_value=_process()
    ) as popen:
        manager.start(_device())
        manager._poll()
        assert manager.restart(_device()) is True
        manager._poll()

    assert popen.call_count == 2
    assert manager.state("TEST123") is SessionState.RUNNING


def test_unexpected_process_termination(manager) -> None:
    process = _process()
    errors: list[tuple[str, str]] = []
    manager.session_error.connect(lambda serial, message: errors.append((serial, message)))

    with patch("screenify.scrcpy_manager.subprocess.Popen", return_value=process):
        manager.start(_device())
        manager._poll()
        process.poll.return_value = 3
        manager._poll()

    assert manager.state("TEST123") is SessionState.FAILED
    assert "exit code 3" in manager.error("TEST123")
    assert errors and "unexpectedly" in errors[0][1]


def test_device_disconnection_stops_session(manager) -> None:
    notices: list[tuple[str, str]] = []
    manager.session_notice.connect(lambda serial, message: notices.append((serial, message)))

    with patch("screenify.scrcpy_manager.subprocess.Popen", return_value=_process()):
        manager.start(_device())
        manager._poll()

    with (
        patch("screenify.scrcpy_manager.os.getpgid", return_value=4242),
        patch("screenify.scrcpy_manager.os.killpg"),
    ):
        manager.handle_device_unavailable("TEST123", "device disconnected")

    assert manager.state("TEST123") is SessionState.IDLE
    assert notices and "device disconnected" in notices[0][1]


def test_shutdown_cleans_up_all_sessions(manager) -> None:
    with patch(
        "screenify.scrcpy_manager.subprocess.Popen", return_value=_process()
    ) as popen:
        manager.start(_device("A"))
        manager.start(_device("B"))
        manager._poll()

    with (
        patch("screenify.scrcpy_manager.os.getpgid", return_value=4242),
        patch("screenify.scrcpy_manager.os.killpg") as killpg,
    ):
        manager.shutdown()

    assert popen.call_count == 2
    assert killpg.call_count == 2
    assert manager.state("A") is SessionState.IDLE
    assert manager.state("B") is SessionState.IDLE


def test_settings_argument_generation() -> None:
    settings = MirroringSettings(
        max_size=720,
        max_fps=30,
        video_bit_rate="4M",
        fullscreen=True,
        window_title="Phone",
        stay_awake=True,
        turn_screen_off=True,
        audio_enabled=False,
    )
    arguments = build_scrcpy_arguments("WIFI:5555", settings, CAPABILITIES)

    assert arguments[:2] == ["--serial", "WIFI:5555"]
    assert "--max-size" in arguments and "720" in arguments
    assert "--max-fps" in arguments and "30" in arguments
    assert "--no-audio" in arguments
    assert "--fullscreen" in arguments
    assert "--stay-awake" in arguments
    assert "--turn-screen-off" in arguments
    assert "Phone — WIFI:5555" in arguments


def test_unsupported_settings_are_omitted() -> None:
    limited = ScrcpyCapabilities(supported=frozenset({"--serial", "--bit-rate"}))
    arguments = build_scrcpy_arguments(
        "USB1", MirroringSettings(video_bit_rate="8M", audio_enabled=True), limited
    )

    assert arguments == ["--serial", "USB1", "--bit-rate", "8M"]
