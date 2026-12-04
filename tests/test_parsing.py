"""Tests for parsing ``adb devices -l`` output."""

from __future__ import annotations

from screenify.devices import DeviceStatus, parse_devices_output

LISTING = """List of devices attached
emulator-5554          device product:sdk_gphone_x86 model:Pixel_2 device:generic_x86 transport_id:1
"""


def test_empty_device_listing() -> None:
    assert parse_devices_output("List of devices attached\n\n") == []


def test_one_connected_device_with_full_metadata() -> None:
    devices = parse_devices_output(LISTING)

    assert len(devices) == 1
    device = devices[0]
    assert device.serial == "emulator-5554"
    assert device.state == "device"
    assert device.status is DeviceStatus.CONNECTED
    assert device.model == "Pixel_2"
    assert device.product == "sdk_gphone_x86"
    assert device.device_id == "generic_x86"
    assert device.transport_id == "1"
    assert device.connection_type == "Emulator"


def test_multiple_connected_devices() -> None:
    output = (
        "List of devices attached\n"
        "ZX1G22B7GV device product:shamu model:Nexus_6 device:shamu transport_id:1\n"
        "emulator-5556 device product:sdk model:Pixel_4 device:generic transport_id:2\n"
    )
    devices = parse_devices_output(output)

    assert [device.serial for device in devices] == ["ZX1G22B7GV", "emulator-5556"]
    assert all(device.status is DeviceStatus.CONNECTED for device in devices)


def test_unauthorized_and_offline_states() -> None:
    output = (
        "List of devices attached\n"
        "AUTH123 unauthorized transport_id:1\n"
        "OFF456 offline transport_id:2\n"
    )
    devices = parse_devices_output(output)

    assert devices[0].status is DeviceStatus.UNAUTHORIZED
    assert devices[1].status is DeviceStatus.OFFLINE
    assert devices[0].state == "unauthorized"
    assert devices[1].state == "offline"


def test_malformed_output_is_skipped() -> None:
    output = (
        "this is not adb output\n"
        "error: no devices/emulators found\n"
        "SERIAL\n"
        "SERIAL nonsense\n"
        "SERIAL device product:foo malformed\n"
    )
    assert parse_devices_output(output) == []


def test_missing_optional_metadata() -> None:
    devices = parse_devices_output("List of devices attached\nABCD1234 device\n")

    assert len(devices) == 1
    assert devices[0].model is None
    assert devices[0].product is None
    assert devices[0].device_id is None
    assert devices[0].manufacturer is None
    assert devices[0].connection_type == "USB"


def test_unknown_state_is_not_classified_as_connected() -> None:
    devices = parse_devices_output("List of devices attached\nSERIAL recovery\n")

    assert len(devices) == 1
    assert devices[0].status is DeviceStatus.UNKNOWN
    assert devices[0].status.label == "Unknown state"


def test_connection_type_for_network_serial() -> None:
    devices = parse_devices_output(
        "List of devices attached\n192.168.1.20:5555 device model:Phone\n"
    )

    assert devices[0].connection_type == "Network (ADB over TCP/IP)"


def test_connection_type_for_mdns_wireless_debugging_serial() -> None:
    devices = parse_devices_output(
        "List of devices attached\n"
        "adb-27161JF66C1234-d3Kpqa._adb-tls-connect._tcp. device model:Pixel_8 device:shiba transport_id:2\n"
    )

    assert devices[0].serial == "adb-27161JF66C1234-d3Kpqa._adb-tls-connect._tcp."
    assert devices[0].status is DeviceStatus.CONNECTED
    assert devices[0].connection_type == "Wi-Fi (wireless debugging)"
