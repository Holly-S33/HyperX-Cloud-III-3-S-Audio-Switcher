"""Print 1 (connected), 0 (disconnected), or exit 2 (unknown)."""
import sys
from threading import Event

import pywinusb.hid as hid

PRODUCTS = (0x02CC, 0x06BE)
QUERY = [12, 2, 3, 1, 0, 2]


def decode(data):
    if len(data) >= 7 and list(data[:6]) == QUERY:
        return {0: 0, 2: 1}.get(data[6])


def query(device):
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
            return None
        for report in device.find_output_reports():
            if report.report_id == QUERY[0]:
                device.set_raw_data_handler(handler)
                report.send(QUERY + [0] * (64 - len(QUERY)))
                return status if ready.wait(1) else None
    finally:
        device.close()


def main():
    devices = hid.HidDeviceFilter(vendor_id=0x03F0).get_devices()
    for device in devices:
        if device.product_id not in PRODUCTS:
            continue
        try:
            value = query(device)
        except Exception as error:
            print(error, file=sys.stderr)
            continue
        if value is not None:
            print(value)
            return 0
    print("No valid headset response", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
