"""Tests for ADB executable discovery and safe command execution."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from screenify import adb as adb_module
from screenify import config
from screenify.adb import AdbCommandError, AdbNotFoundError, AdbTimeoutError


def test_find_adb_uses_path_lookup() -> None:
    with patch("screenify.adb.shutil.which", return_value="/usr/bin/adb") as which:
        assert adb_module.find_adb() == "/usr/bin/adb"
    which.assert_called_once_with("adb")


def test_find_adb_returns_none_when_missing() -> None:
    with patch("screenify.adb.shutil.which", return_value=None):
        assert adb_module.find_adb() is None


def test_is_adb_available_reflects_lookup() -> None:
    with patch("screenify.adb.find_adb", return_value="/usr/bin/adb"):
        assert adb_module.is_adb_available() is True
    with patch("screenify.adb.find_adb", return_value=None):
        assert adb_module.is_adb_available() is False


def test_run_adb_success_uses_argument_list() -> None:
    completed = subprocess.CompletedProcess(
        args=["/usr/bin/adb", "devices", "-l"],
        returncode=0,
        stdout="List of devices attached\n",
        stderr="",
    )
    with patch.object(adb_module.subprocess, "run", return_value=completed) as run:
        result = adb_module.run_adb(["devices", "-l"], adb_path="/usr/bin/adb")

    assert result.stdout == "List of devices attached\n"
    assert result.returncode == 0
    run.assert_called_once_with(
        ["/usr/bin/adb", "devices", "-l"],
        capture_output=True,
        text=True,
        timeout=config.ADB_TIMEOUT_SECONDS,
        check=False,
    )


def test_run_adb_command_failure_is_classified() -> None:
    completed = subprocess.CompletedProcess(
        args=["adb", "devices"], returncode=1, stdout="", stderr="error: bad request"
    )
    with patch.object(adb_module.subprocess, "run", return_value=completed):
        with pytest.raises(AdbCommandError) as exc_info:
            adb_module.run_adb(["devices"], adb_path="/usr/bin/adb")

    assert exc_info.value.returncode == 1
    assert "bad request" in str(exc_info.value)


def test_run_adb_timeout_is_classified() -> None:
    timeout = subprocess.TimeoutExpired(cmd=["adb", "devices"], timeout=10)
    with patch.object(adb_module.subprocess, "run", side_effect=timeout):
        with pytest.raises(AdbTimeoutError, match="timed out"):
            adb_module.run_adb(["devices"], adb_path="/usr/bin/adb")


def test_run_adb_without_executable_is_classified() -> None:
    with patch("screenify.adb.find_adb", return_value=None):
        with patch.object(adb_module.subprocess, "run") as run:
            with pytest.raises(AdbNotFoundError, match="android-tools"):
                adb_module.run_adb(["devices"], timeout=10)
    run.assert_not_called()


def test_run_adb_disappeared_executable_is_classified() -> None:
    with patch.object(adb_module.subprocess, "run", side_effect=FileNotFoundError):
        with pytest.raises(AdbNotFoundError):
            adb_module.run_adb(["devices"], adb_path="/usr/bin/adb")
