"""Safe, bounded execution of the system ADB executable."""

from __future__ import annotations

import logging
import shutil
import subprocess
from dataclasses import dataclass
from collections.abc import Sequence

from screenify import config

logger = logging.getLogger(__name__)


class AdbError(RuntimeError):
    """Base class for ADB-related failures."""


class AdbNotFoundError(AdbError):
    """The ADB executable could not be located."""


class AdbTimeoutError(AdbError):
    """An ADB command exceeded its time limit."""


class AdbCommandError(AdbError):
    """ADB ran but reported a failure through its exit code."""

    def __init__(self, command: Sequence[str], returncode: int, stderr: str) -> None:
        self.command = list(command)
        self.returncode = returncode
        self.stderr = stderr.strip()
        detail = f": {self.stderr}" if self.stderr else ""
        super().__init__(f"ADB command failed (exit {returncode}){detail}")


@dataclass(frozen=True)
class AdbResult:
    """Captured output of a successful ADB invocation."""

    stdout: str
    stderr: str
    returncode: int


def find_adb() -> str | None:
    """Locate ADB on PATH without assuming a hardcoded installation path."""
    return shutil.which("adb")


def is_adb_available() -> bool:
    """Return whether the ADB executable can be found on PATH."""
    return find_adb() is not None


def run_adb(
    arguments: Sequence[str],
    *,
    adb_path: str | None = None,
    timeout: int = config.ADB_TIMEOUT_SECONDS,
) -> AdbResult:
    """Run ADB with argument lists, capture output, and classify failures.

    Raises:
        AdbNotFoundError: no executable or the executable disappeared.
        AdbTimeoutError: the command did not finish before ``timeout``.
        AdbCommandError: ADB returned a non-zero exit code.
        AdbError: the process could not be started for another reason.
    """
    executable = adb_path or find_adb()
    if executable is None:
        raise AdbNotFoundError(config.ADB_INSTALL_HINT)

    command = [executable, *arguments]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        logger.warning("ADB executable is no longer available: %s", executable)
        raise AdbNotFoundError(config.ADB_INSTALL_HINT) from exc
    except subprocess.TimeoutExpired as exc:
        logger.warning("ADB command timed out after %ss: %s", timeout, command)
        raise AdbTimeoutError(
            f"ADB command timed out after {timeout} seconds."
        ) from exc
    except OSError as exc:
        logger.exception("Could not start ADB process")
        raise AdbError(f"Could not start ADB: {exc}") from exc

    result = AdbResult(
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
        returncode=completed.returncode,
    )
    if result.returncode != 0:
        logger.warning(
            "ADB command failed with exit %s: %s | stderr: %s",
            result.returncode,
            command,
            result.stderr.strip(),
        )
        raise AdbCommandError(command, result.returncode, result.stderr)
    return result
