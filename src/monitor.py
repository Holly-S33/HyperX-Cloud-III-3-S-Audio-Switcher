"""Windowless login monitor. Launch PowerShell only for playback changes."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic
from typing import Iterable, Iterator, Optional, Tuple

SRC = Path(__file__).resolve().parent
RUNTIME = SRC.parent / ".runtime"
sys.path[:0] = [str(SRC), str(RUNTIME)]
RETRY_DELAYS = (3, 10, 30)


def load_timing(path: Path) -> Tuple[int, int, Tuple[int, ...]]:
    from hyperx_status import POLL_SECONDS, RECONNECT_SECONDS

    config = json.loads(path.read_text(encoding="utf-8-sig"))
    poll = config.get("PollInterval", POLL_SECONDS)
    reconnect = config.get("ReconnectInterval", RECONNECT_SECONDS)
    delays = config.get("RetryDelays", RETRY_DELAYS)
    if not isinstance(delays, (list, tuple)) or not delays:
        raise ValueError("RetryDelays must be a non-empty array")
    if any(type(n) is not int or n <= 0 for n in (poll, reconnect, *delays)):
        raise ValueError("Polling, reconnect and retry intervals must be positive whole seconds")
    return poll, reconnect, tuple(delays)


@contextmanager
def single_instance(name: str) -> Iterator[bool]:
    """Keep the named mutex alive until shutdown, including across sessions."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    ctypes.set_last_error(0)
    handle = kernel.CreateMutexW(None, False, name)
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        yield error != 183  # ERROR_ALREADY_EXISTS
    finally:
        kernel.CloseHandle(handle)


def route(state: int) -> None:
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run(
        [str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
         "RemoteSigned", "-File", str(SRC / "AudioSwitch.ps1"), "-State", str(state)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW, check=True, timeout=15,
    )


@dataclass
class PlaybackAttempt:
    """Track one uninterrupted run of the same headset state."""

    target: int
    delays: Tuple[int, ...]
    verified: bool = False
    retry_at: float = 0
    failures: int = 0
    last_error: Optional[str] = None

    def due(self) -> bool:
        return not self.verified and monotonic() >= self.retry_at

    def failed(self, exc: Exception) -> None:
        delay = self.delays[min(self.failures, len(self.delays) - 1)]
        self.retry_at = monotonic() + delay
        self.failures += 1
        detail = (getattr(exc, "stderr", None) or b"").decode("mbcs", errors="replace")
        message = detail.strip() or str(exc)
        if message != self.last_error:
            logging.error("Playback failed, headset connected=%s: %s", self.target, message)
            self.last_error = message


def monitor(stream: Iterable[Optional[int]], delays: Tuple[int, ...] = RETRY_DELAYS) -> None:
    attempt = None
    for state in stream:
        if state is None:
            attempt = None
            continue
        if attempt is None or state != attempt.target:
            attempt = PlaybackAttempt(state, delays)
        if not attempt.due():
            continue
        try:
            route(state)
        except (OSError, subprocess.SubprocessError) as exc:
            attempt.failed(exc)
        else:
            attempt.verified = True
            logging.info("Playback verified, headset connected=%s", state)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s",
        handlers=[RotatingFileHandler(RUNTIME / "AudioSwitch.log", maxBytes=262144,
                                      backupCount=1, encoding="utf-8")],
    )
    try:
        from hyperx_status import readings
        poll, reconnect, delays = load_timing(RUNTIME / "config.json")
        logging.info("Monitor started, PID=%s", os.getpid())
        monitor(readings(poll, reconnect), delays)
    except Exception:
        logging.exception("Monitor stopped")
        sys.exit(1)


if __name__ == "__main__":
    user = os.environ["USERDOMAIN"] + "." + os.environ["USERNAME"]
    with single_instance(r"Global\HyperXAudioSwitch." + user.casefold()) as first:
        if first:
            main()
        elif sys.stderr:
            print("HyperX Audio Switch is already running.", file=sys.stderr)
