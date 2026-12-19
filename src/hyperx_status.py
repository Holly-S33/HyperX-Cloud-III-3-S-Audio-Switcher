"""Read one headset state, or stream states from a persistent HID session."""
import argparse
from contextlib import closing
import sys
from threading import Event
import time

import pywinusb.hid as hid

PRODUCTS = (0x02CC, 0x06BE)
QUERY = [12, 2, 3, 1, 0, 2]
POLL_SECONDS = 3
RETRY_SECONDS = 15


def decode(data):
    if len(data) >= 7 and list(data[:6]) == QUERY:
        return {0: 0, 2: 1}.get(data[6])


def session(device):
    ready = Event()
    status = None

    def handler(data):
        nonlocal status
        value = decode(data)
        if value is not None:
            status = value
            ready.set()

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
            ready.clear()
            report.send(QUERY + [0] * (64 - len(QUERY)))
            if not ready.wait(1):
                return
            yield status
            time.sleep(POLL_SECONDS)
    finally:
        device.close()


def readings():
    while True:
        try:
            devices = hid.HidDeviceFilter(vendor_id=0x03F0).get_devices()
        except Exception:
            devices = []
        for device in devices:
            if device.product_id in PRODUCTS:
                try:
                    yield from session(device)
                except Exception:
                    # An unplug or resume can invalidate an open HID handle.
                    continue
        yield None
        time.sleep(RETRY_SECONDS)


def main():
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


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
