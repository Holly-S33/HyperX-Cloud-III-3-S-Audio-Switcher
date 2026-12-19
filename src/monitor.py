"""Windowless login monitor. Launch PowerShell only for playback changes."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

SRC = Path(__file__).resolve().parent
RUNTIME = SRC.parent / ".runtime"
sys.path[:0] = [str(SRC), str(RUNTIME)]
RETRY_DELAYS = (3, 10, 30)


@contextmanager
def single_instance(name):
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


def route(state):
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run(
        [str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
         "RemoteSigned", "-File", str(SRC / "AudioSwitch.ps1"), "-State", str(state)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW, check=True, timeout=15,
    )


def monitor(stream):
    verified = None
    observed = None
    retry_at = 0
    failures = 0
    last_error = None
    for state in stream:
        if state != observed:
            observed = state
            failures = 0
            retry_at = 0
            last_error = None
        if state is None:
            verified = None
            continue
        if state == verified or monotonic() < retry_at:
            continue
        try:
            route(state)
        except (OSError, subprocess.SubprocessError) as exc:
            # The endpoint may already have changed before verification failed.
            verified = None
            delay = RETRY_DELAYS[min(failures, len(RETRY_DELAYS) - 1)]
            retry_at = monotonic() + delay
            failures += 1
            detail = (getattr(exc, "stderr", None) or b"").decode("mbcs", errors="replace")
            message = detail.strip() or str(exc)
            if message != last_error:
                logging.error("Playback failed, headset connected=%s: %s", state, message)
            last_error = message
            continue
        verified = state
        logging.info("Playback verified, headset connected=%s", state)


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s",
        handlers=[RotatingFileHandler(RUNTIME / "AudioSwitch.log", maxBytes=262144,
                                      backupCount=1, encoding="utf-8")],
    )
    try:
        from hyperx_status import readings
        logging.info("Monitor started, PID=%s", os.getpid())
        monitor(readings())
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
