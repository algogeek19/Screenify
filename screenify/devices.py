"""ADB device listing, parsing, and metadata retrieval."""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from enum import Enum

from screenify import config
from screenify.adb import AdbError, run_adb

logger = logging.getLogger(__name__)

_KNOWN_ADB_STATES = frozenset(
    {
        "device",
        "unauthorized",
        "offline",
        "recovery",
        "sideload",
        "sideload-auto-reboot",
        "bootloader",
    }
)
_DISAPPEARED_MESSAGES = ("not found", "no devices", "device offline", "is offline")


class DeviceStatus(Enum):
    """Screenify-facing status derived from an ADB connection state."""

    CONNECTED = "connected"
    UNAUTHORIZED = "unauthorized"
    OFFLINE = "offline"
    UNKNOWN = "unknown"

    @property
    def label(self) -> str:
        return {
            DeviceStatus.CONNECTED: "Connected",
            DeviceStatus.UNAUTHORIZED: "Unauthorized",
            DeviceStatus.OFFLINE: "Offline",
            DeviceStatus.UNKNOWN: "Unknown state",
        }[self]


def status_from_adb_state(state: str) -> DeviceStatus:
    """Map an ADB state to a status, treating anything unfamiliar as unknown."""
    return {
        "device": DeviceStatus.CONNECTED,
        "unauthorized": DeviceStatus.UNAUTHORIZED,
        "offline": DeviceStatus.OFFLINE,
    }.get(state.lower(), DeviceStatus.UNKNOWN)


@dataclass(frozen=True)
class Device:
    """One entry reported by ADB. Only confirmed values are populated."""

    serial: str
    state: str
    model: str | None = None
    product: str | None = None
    device_id: str | None = None
    manufacturer: str | None = None
    transport_id: str | None = None

    @property
    def status(self) -> DeviceStatus:
        return status_from_adb_state(self.state)

    @property
    def connection_type(self) -> str | None:
        """Infer the transport from ADB's serial format, never from metadata."""
        serial = self.serial.lower()
        if serial.startswith("emulator-"):
            return "Emulator"
        if ":" in self.serial:
            return "Network (ADB over TCP/IP)"
        if serial.startswith("adb-") or "._adb" in serial or "._tcp" in serial:
            return "Wi-Fi (wireless debugging)"
        return "USB"


def _is_non_device_line(line: str) -> bool:
    lowered = line.lower()
    return (
        lowered.startswith("list of devices attached")
        or lowered.startswith("daemon ")
        or lowered.startswith("* daemon")
    )


def parse_devices_output(output: str) -> list[Device]:
    """Parse ``adb devices -l`` output; malformed lines are skipped and logged."""
    devices: list[Device] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or _is_non_device_line(line):
            continue

        parts = line.split()
        if len(parts) < 2:
            logger.warning("Skipping malformed ADB device line: %r", raw_line)
            continue

        serial, state = parts[0], parts[1]
        if state not in _KNOWN_ADB_STATES:
            logger.warning("Skipping line with unrecognized ADB state: %r", raw_line)
            continue

        fields: dict[str, str] = {}
        for token in parts[2:]:
            if ":" not in token:
                logger.warning("Skipping malformed ADB device line: %r", raw_line)
                fields.clear()
                break
            key, _, value = token.partition(":")
            fields[key] = value
        if not fields and len(parts) > 2:
            continue

        devices.append(
            Device(
                serial=serial,
                state=state,
                model=fields.get("model") or None,
                product=fields.get("product") or None,
                device_id=fields.get("device") or None,
                transport_id=fields.get("transport_id") or None,
            )
        )
    return devices


def _read_property(serial: str, property_name: str, adb_path: str | None) -> str | None:
    """Read one device property, returning None when it is unavailable."""
    try:
        result = run_adb(
            ["-s", serial, "shell", "getprop", property_name],
            adb_path=adb_path,
            timeout=config.METADATA_TIMEOUT_SECONDS,
        )
    except AdbError as exc:
        logger.warning("Could not read %s from %s: %s", property_name, serial, exc)
        return None

    stderr = result.stderr.lower()
    if any(message in stderr for message in _DISAPPEARED_MESSAGES):
        logger.warning("Device %s disappeared while reading %s", serial, property_name)
        return None

    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return lines[0] if lines else None


def enrich_devices(
    devices: list[Device],
    *,
    adb_path: str | None = None,
    metadata_cache: dict[str, dict[str, str | None]] | None = None,
) -> list[Device]:
    """Add metadata for connected devices, caching lookups by serial."""
    cache = metadata_cache if metadata_cache is not None else {}
    enriched: list[Device] = []

    for device in devices:
        if device.status is not DeviceStatus.CONNECTED:
            enriched.append(device)
            continue

        device_cache = cache.setdefault(device.serial, {})
        if "manufacturer" not in device_cache:
            device_cache["manufacturer"] = _read_property(
                device.serial, "ro.product.manufacturer", adb_path
            )
        if not device.model and "model" not in device_cache:
            device_cache["model"] = _read_property(
                device.serial, "ro.product.model", adb_path
            )

        enriched.append(
            replace(
                device,
                manufacturer=device.manufacturer or device_cache.get("manufacturer"),
                model=device.model or device_cache.get("model"),
            )
        )
    return enriched


def get_devices(
    *,
    adb_path: str | None = None,
    metadata_cache: dict[str, dict[str, str | None]] | None = None,
) -> list[Device]:
    """List devices according to ADB and attach available metadata."""
    result = run_adb(["devices", "-l"], adb_path=adb_path)
    if result.stderr.strip():
        logger.debug("ADB diagnostics: %s", result.stderr.strip())
    return enrich_devices(
        parse_devices_output(result.stdout),
        adb_path=adb_path,
        metadata_cache=metadata_cache,
    )
