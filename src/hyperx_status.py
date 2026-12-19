"""Read one headset state, or stream states from a persistent HID session."""
import argparse
from contextlib import closing
import logging
import sys
from threading import Event
import time
from typing import Generator, Optional, Sequence

import pywinusb.hid as hid

PRODUCTS = (0x02CC, 0x06BE)
QUERY = [12, 2, 3, 1, 0, 2]
POLL_SECONDS = 3
RECONNECT_SECONDS = 15


def decode(data: Sequence[int]) -> Optional[int]:
    if len(data) >= 7 and list(data[:6]) == QUERY:
        return {0: 0, 2: 1}.get(data[6])
    return None


def session(device: hid.HidDevice, poll: int = POLL_SECONDS) -> Generator[int, None, None]:
    ready = Event()
    status = None
    unexpected = None

    def handler(data: Sequence[int]) -> None:
        nonlocal status, unexpected
        value = decode(data)
        if value is not None:
            status = value
            ready.set()
        elif data and data[0] == QUERY[0]:
            unexpected = bytes(data[:7]).hex(" ")

    try:
        device.open()
        caps = device.hid_caps
        if caps.usage_page != 0x1C0 or caps.output_report_byte_length != 64:
            return
        report = next((r for r in device.find_output_reports()
                       if r.report_id == QUERY[0]), None)
        if report is None:
            return
        device.set_raw_data_handler(handler)
        while True:
            unexpected = None
            ready.clear()
            report.send(QUERY + [0] * (64 - len(QUERY)))
            if not ready.wait(1):
                if unexpected is not None:
                    raise ValueError(f"Unexpected status reply: {unexpected}")
                raise TimeoutError("No HID response within one second")
            assert status is not None  # Only valid replies signal the event.
            yield status
            time.sleep(poll)
    finally:
        device.close()


def readings(
    poll: int = POLL_SECONDS, reconnect: int = RECONNECT_SECONDS
) -> Generator[Optional[int], None, None]:
    last_problem = None
    while True:
        try:
            devices = [d for d in hid.HidDeviceFilter(vendor_id=0x03F0).get_devices()
                       if d.product_id in PRODUCTS]
            problem = "No compatible HID interface" if devices else "Receiver not found"
        except Exception as exc:
            problem = f"HID enumeration failed: {exc}"
            devices = []
        for device in devices:
            try:
                with closing(session(device, poll)) as stream:
                    for value in stream:
                        last_problem = None
                        yield value
            except Exception as exc:
                problem = f"HID {device.product_id:04X} {type(exc).__name__}: {exc}"
        if problem != last_problem:
            logging.warning("%s", problem)
            last_problem = problem
        yield None
        time.sleep(reconnect)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=1, help="0 streams indefinitely")
    count = parser.parse_args().count
    if count < 0:
        parser.error("count must be nonnegative")
    failed = False
    with closing(readings()) as stream:
        for index, value in enumerate(stream, 1):
            if value is None:
                failed = True
                if count == 1:
                    print("No valid headset response", file=sys.stderr)
                    return 2
            print("unknown" if value is None else value, flush=True)
            if index == count:
                return 2 if failed else 0
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
