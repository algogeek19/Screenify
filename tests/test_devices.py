"""Tests for device discovery, metadata caching, and failure handling."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from screenify import config
from screenify.adb import AdbCommandError, AdbResult
from screenify.devices import DeviceStatus, get_devices


def _listing(*lines: str) -> AdbResult:
    return AdbResult("List of devices attached\n" + "\n".join(lines) + "\n", "", 0)


def test_get_devices_with_empty_listing_makes_no_metadata_calls() -> None:
    calls: list[list[str]] = []

    def fake_run(arguments, *, adb_path=None, timeout=config.ADB_TIMEOUT_SECONDS):
        calls.append(list(arguments))
        return _listing()

    with patch("screenify.devices.run_adb", side_effect=fake_run):
        devices = get_devices()

    assert devices == []
    assert calls == [["devices", "-l"]]


def test_get_devices_populates_metadata_for_connected_device() -> None:
    def fake_run(arguments, *, adb_path=None, timeout=config.ADB_TIMEOUT_SECONDS):
        if list(arguments) == ["devices", "-l"]:
            return _listing("SERIAL1 device model:Pixel_8 transport_id:1")
        assert arguments[1] == "SERIAL1"
        property_name = arguments[4]
        return AdbResult("Google\n" if "manufacturer" in property_name else "", "", 0)

    with patch("screenify.devices.run_adb", side_effect=fake_run):
        devices = get_devices()

    assert len(devices) == 1
    assert devices[0].serial == "SERIAL1"
    assert devices[0].manufacturer == "Google"
    assert devices[0].status is DeviceStatus.CONNECTED


def test_get_devices_handles_multiple_devices_with_identical_models() -> None:
    def fake_run(arguments, *, adb_path=None, timeout=config.ADB_TIMEOUT_SECONDS):
        if list(arguments) == ["devices", "-l"]:
            return _listing(
                "SERIAL1 device model:Pixel_8 transport_id:1",
                "SERIAL2 device model:Pixel_8 transport_id:2",
            )
        return AdbResult("Google\n", "", 0)

    with patch("screenify.devices.run_adb", side_effect=fake_run):
        devices = get_devices()

    assert [device.serial for device in devices] == ["SERIAL1", "SERIAL2"]
    assert all(device.model == "Pixel_8" for device in devices)
    assert all(device.manufacturer == "Google" for device in devices)


def test_unauthorized_and_offline_devices_skip_metadata_calls() -> None:
    calls: list[list[str]] = []

    def fake_run(arguments, *, adb_path=None, timeout=config.ADB_TIMEOUT_SECONDS):
        calls.append(list(arguments))
        return _listing("AUTH123 unauthorized", "OFF456 offline")

    with patch("screenify.devices.run_adb", side_effect=fake_run):
        devices = get_devices()

    assert [device.status for device in devices] == [
        DeviceStatus.UNAUTHORIZED,
        DeviceStatus.OFFLINE,
    ]
    assert calls == [["devices", "-l"]]


def test_malformed_listing_returns_no_devices() -> None:
    with patch(
        "screenify.devices.run_adb",
        return_value=AdbResult("error: no devices/emulators found\n", "", 0),
    ):
        assert get_devices() == []


def test_missing_optional_metadata_stays_none() -> None:
    def fake_run(arguments, *, adb_path=None, timeout=config.ADB_TIMEOUT_SECONDS):
        if list(arguments) == ["devices", "-l"]:
            return _listing("SERIAL1 device transport_id:1")
        return AdbResult("\n", "", 0)

    with patch("screenify.devices.run_adb", side_effect=fake_run):
        devices = get_devices()

    assert devices[0].manufacturer is None
    assert devices[0].model is None
    assert devices[0].product is None


def test_model_is_read_when_listing_omits_it() -> None:
    def fake_run(arguments, *, adb_path=None, timeout=config.ADB_TIMEOUT_SECONDS):
        if list(arguments) == ["devices", "-l"]:
            return _listing("SERIAL1 device transport_id:1")
        if arguments[4].endswith("manufacturer"):
            return AdbResult("Google\n", "", 0)
        return AdbResult("Pixel_9\n", "", 0)

    with patch("screenify.devices.run_adb", side_effect=fake_run):
        devices = get_devices()

    assert devices[0].manufacturer == "Google"
    assert devices[0].model == "Pixel_9"


def test_device_disappearing_during_metadata_retrieval_is_safe() -> None:
    def fake_run(arguments, *, adb_path=None, timeout=config.ADB_TIMEOUT_SECONDS):
        if list(arguments) == ["devices", "-l"]:
            return _listing("SERIAL1 device model:Pixel_8 transport_id:1")
        raise AdbCommandError(
            ["adb", "-s", "SERIAL1", "shell", "getprop"],
            1,
            "error: device 'SERIAL1' not found",
        )

    with patch("screenify.devices.run_adb", side_effect=fake_run):
        devices = get_devices()

    assert len(devices) == 1
    assert devices[0].manufacturer is None
    assert devices[0].model == "Pixel_8"


def test_metadata_cache_prevents_repeated_requests() -> None:
    metadata_calls: list[list[str]] = []

    def fake_run(arguments, *, adb_path=None, timeout=config.ADB_TIMEOUT_SECONDS):
        if list(arguments) == ["devices", "-l"]:
            return _listing("SERIAL1 device model:Pixel_8")
        metadata_calls.append(list(arguments))
        return AdbResult("Google\n", "", 0)

    cache: dict[str, dict[str, str | None]] = {}
    with patch("screenify.devices.run_adb", side_effect=fake_run):
        get_devices(metadata_cache=cache)
        get_devices(metadata_cache=cache)

    assert len(metadata_calls) == 1


def test_adb_daemon_error_is_propagated() -> None:
    failure = AdbCommandError(["adb", "devices", "-l"], 1, "daemon not running")
    with patch("screenify.devices.run_adb", side_effect=failure):
        with pytest.raises(AdbCommandError):
            get_devices()
