"""Windowless login monitor. Launch PowerShell only for playback changes."""
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess
import sys

SRC = Path(__file__).resolve().parent
RUNTIME = SRC.parent / ".runtime"
sys.path[:0] = [str(SRC), str(RUNTIME)]


def route(state):
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run(
        [str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
         "RemoteSigned", "-File", str(SRC / "AudioSwitch.ps1"), "-State", str(state)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW, check=True, timeout=15,
    )


def monitor(stream):
    previous = None
    last_error = None
    for state in stream:
        if state is None:
            if last_error != "unavailable":
                logging.warning("Headset status unavailable")
            previous = None
            last_error = "unavailable"
            continue
        if state == previous:
            continue
        try:
            route(state)
        except (OSError, subprocess.SubprocessError) as exc:
            message = str(exc)
            if message != last_error:
                logging.error("Playback failed: %s %s", message, getattr(exc, "stderr", b""))
            last_error = message
            continue
        previous = state
        last_error = None
        logging.info("Playback verified, headset connected=%s", state)


if __name__ == "__main__":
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
