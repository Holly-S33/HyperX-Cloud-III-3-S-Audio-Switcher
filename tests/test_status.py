from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / ".runtime")]
import hyperx_status as status


class DetectorTests(unittest.TestCase):
    def test_decode(self):
        self.assertEqual(status.decode(status.QUERY + [2]), 1)
        self.assertEqual(status.decode(status.QUERY + [0]), 0)
        for data in ([], status.QUERY, [12] * 7, status.QUERY + [99]):
            self.assertIsNone(status.decode(data))

    def test_timeout(self):
        device = Mock()
        device.hid_caps.usage_page = 448
        device.hid_caps.output_report_byte_length = 64
        report = Mock(report_id=12)
        device.find_output_reports.return_value = [report]
        with patch.object(status, "Event") as event:
            event.return_value.wait.return_value = False
            self.assertIsNone(status.query(device))
        report.send.assert_called_once_with(status.QUERY + [0] * 58)
        device.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
