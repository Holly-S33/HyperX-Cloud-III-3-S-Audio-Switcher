from contextlib import closing
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / ".runtime")]
import hyperx_status as status


def receiver(*responses):
    device = Mock(product_id=0x02CC)
    device.hid_caps.usage_page = 448
    device.hid_caps.output_report_byte_length = 64
    report = Mock(report_id=12)
    device.find_output_reports.return_value = [report]
    replies = iter(responses)

    def send(payload):
        response = next(replies)
        if isinstance(response, Exception):
            raise response
        if response is not None:
            callback = device.set_raw_data_handler.call_args.args[0]
            callback(status.QUERY + [response])

    report.send.side_effect = send
    return device


class DetectorTests(unittest.TestCase):
    def test_decode(self):
        self.assertEqual(status.decode(status.QUERY + [2]), 1)
        self.assertEqual(status.decode(status.QUERY + [0]), 0)
        for data in ([], status.QUERY, [12] * 7, status.QUERY + [99]):
            self.assertIsNone(status.decode(data))

    @patch.object(status.time, "sleep")
    @patch.object(status.hid, "HidDeviceFilter")
    def test_reuse(self, finder, sleep):
        device = receiver(2, 2, 0, 2)
        finder.return_value.get_devices.return_value = [device]
        with closing(status.readings()) as stream:
            self.assertEqual([next(stream) for _ in range(4)], [1, 1, 0, 1])
        finder.assert_called_once()
        device.open.assert_called_once()
        device.set_raw_data_handler.assert_called_once()
        device.close.assert_called_once()
        self.assertEqual(sleep.call_args_list, [call(3)] * 3)

    @patch.object(status.time, "sleep")
    @patch.object(status.hid, "HidDeviceFilter")
    def test_configured_intervals(self, finder, sleep):
        finder.return_value.get_devices.side_effect = [[], [receiver(2, 0)]]
        with closing(status.readings(5, 20)) as stream, self.assertLogs(level="WARNING"):
            self.assertEqual([next(stream) for _ in range(3)], [None, 1, 0])
        self.assertEqual(sleep.call_args_list, [call(20), call(5)])

    @patch.object(status.time, "sleep")
    @patch.object(status.hid, "HidDeviceFilter")
    def test_reconnect(self, finder, sleep):
        old = receiver(2, OSError("unplugged"))
        new = receiver(0)
        finder.return_value.get_devices.side_effect = [[old], [], [new]]
        with closing(status.readings()) as stream, self.assertLogs(level="WARNING") as log:
            self.assertEqual([next(stream) for _ in range(4)], [1, None, None, 0])
        self.assertIn("unplugged", log.output[0])
        self.assertIn("not found", log.output[1])
        old.close.assert_called_once()
        new.close.assert_called_once()
        self.assertEqual(sleep.call_args_list, [call(3), call(15), call(15)])

    @patch.object(status.time, "sleep")
    def test_timeout_does_not_reuse_previous_answer(self, sleep):
        device = receiver(2, None)
        stream = status.session(device)
        self.assertEqual(next(stream), 1)
        with self.assertRaises(TimeoutError):
            next(stream)
        report = device.find_output_reports.return_value[0]
        report.send.assert_called_with(status.QUERY + [0] * 58)
        device.close.assert_called_once()

    @patch.object(status.time, "sleep")
    @patch.object(status.hid, "HidDeviceFilter")
    def test_diagnostics_deduplicate_and_reset_after_recovery(self, finder, sleep):
        finder.return_value.get_devices.side_effect = [
            [], [], PermissionError("blocked"), [receiver(99)], [receiver(2, 99)]
        ]
        with closing(status.readings()) as stream, self.assertLogs(level="WARNING") as log:
            self.assertEqual([next(stream) for _ in range(6)], [None, None, None, None, 1, None])
        self.assertEqual(len(log.output), 4)
        self.assertIn("not found", log.output[0])
        self.assertIn("blocked", log.output[1])
        self.assertIn("Unexpected", log.output[2])
        self.assertEqual(log.output[2], log.output[3])


if __name__ == "__main__":
    unittest.main()
