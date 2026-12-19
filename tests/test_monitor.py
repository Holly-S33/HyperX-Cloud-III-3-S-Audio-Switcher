import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / ".runtime")]
import monitor


class MonitorTests(unittest.TestCase):
    def test_timing_config(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text('{"Headset":"H"}', encoding="utf-8-sig")
            self.assertEqual(monitor.load_timing(path), (3, 15, (3, 10, 30)))
            settings = {"PollInterval": 5, "ReconnectInterval": 20, "RetryDelays": [6, 12]}
            path.write_text(json.dumps(settings), encoding="utf-8-sig")
            self.assertEqual(monitor.load_timing(path), (5, 20, (6, 12)))

    def test_invalid_timing_cannot_create_a_busy_loop(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            for invalid in ({"PollInterval": 0}, {"ReconnectInterval": True},
                            {"RetryDelays": []}, {"RetryDelays": [-1]}, {"RetryDelays": "3"}):
                with self.subTest(invalid=invalid):
                    path.write_text(json.dumps(invalid), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        monitor.load_timing(path)

    @patch.object(monitor, "route", side_effect=[OSError("busy"), None])
    def test_custom_retry_delay(self, route):
        with patch.object(monitor, "monotonic", return_value=0) as clock:
            def samples():
                yield 0
                clock.return_value = 4
                yield 0
                self.assertEqual(route.call_count, 1)
                clock.return_value = 5
                yield 0
                yield 0

            with self.assertLogs(level="ERROR"):
                monitor.monitor(samples(), (5,))
            self.assertEqual(route.call_count, 2)

    @patch.object(monitor, "route")
    def test_route_changes_and_recovery(self, route):
        monitor.monitor([1, 1, 0, 0, None, None, 0, 1])
        self.assertEqual(route.call_args_list, [call(1), call(0), call(0), call(1)])

    @patch.object(monitor, "route", side_effect=OSError("missing endpoint"))
    def test_backoff_while_still_sampling(self, route):
        attempts = []

        def samples():
            for second in (0, 2, 3, 6, 12, 13, 42, 43, 72, 73):
                clock.return_value = second
                yield 0
                if route.call_count > len(attempts):
                    attempts.append(second)

        with patch.object(monitor, "monotonic") as clock, self.assertLogs(level="ERROR") as log:
            monitor.monitor(samples())
        self.assertEqual(attempts, [0, 3, 13, 43, 73])
        self.assertEqual(len(log.output), 1)

    @patch.object(monitor, "route", side_effect=[None, OSError("verification"), None])
    def test_changed_state_bypasses_backoff_after_failure(self, route):
        with self.assertLogs(level="ERROR"):
            monitor.monitor([1, 0, 1, 1])
        self.assertEqual(route.call_args_list, [call(1), call(0), call(1)])

    @patch.object(monitor, "route", side_effect=[OSError("busy"), None])
    def test_receiver_recovery_cancels_backoff(self, route):
        with self.assertLogs(level="ERROR"):
            monitor.monitor([0, None, 0, 0])
        self.assertEqual(route.call_args_list, [call(0), call(0)])

    def test_mutex_exclusive_and_released(self):
        name = rf"Local\HyperXTest-{os.getpid()}"
        with monitor.single_instance(name) as first:
            self.assertTrue(first)
            with monitor.single_instance(name) as second:
                self.assertFalse(second)
        with monitor.single_instance(name) as third:
            self.assertTrue(third)

    @patch.object(monitor.subprocess, "run")
    def test_no_console(self, run):
        monitor.route(1)
        self.assertEqual(run.call_args.kwargs["creationflags"],
                         monitor.subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    unittest.main()
