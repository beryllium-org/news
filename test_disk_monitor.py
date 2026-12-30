import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import disk_monitor as monitor

from disk_monitor import smart_report


class InventoryTests(unittest.TestCase):
    @patch("disk_monitor.array_report", return_value={})
    @patch("disk_monitor.scan", return_value=[{"name": "/dev/nvme0", "type": "nvme"}])
    @patch("disk_monitor.read_device")
    def test_persistent_degradation_and_permissions(self, read, scan, arrays):
        data = {
            "serial_number": "S1",
            "smart_status": {"passed": True},
            "nvme_smart_health_information_log": {"media_errors": 0},
        }
        read.return_value = (data, 0)
        with TemporaryDirectory() as root, patch.object(
            monitor, "HISTORY", Path(root) / "private/drives.json"
        ), patch.object(
            monitor, "REPORT", Path(root) / "public/health.json"
        ), patch.object(
            monitor, "sleep", side_effect=StopIteration
        ):
            for count, state in [(0, "OK"), (1, "CRIT"), (1, "CRIT")]:
                data["nvme_smart_health_information_log"]["media_errors"] = count
                with self.assertRaises(StopIteration):
                    monitor.monitor(dict)
                report = json.loads(monitor.REPORT.read_text())
                self.assertEqual(report["smart"]["/dev/nvme0"]["state"], state)
            self.assertEqual(monitor.HISTORY.stat().st_mode & 0o777, 0o600)
            self.assertEqual(monitor.REPORT.stat().st_mode & 0o777, 0o644)

    @patch("disk_monitor.read_device")
    @patch("disk_monitor.scan")
    def test_move_then_replacement(self, scan, read):
        history = {}
        scan.return_value = [{"name": "/dev/sda", "type": "sat"}]
        data = {"serial_number": "one", "smart_status": {"passed": True}}
        read.return_value = (data, 0)
        smart_report(history, 100)
        scan.return_value = [{"name": "/dev/sdb", "type": "sat"}]
        self.assertEqual(list(smart_report(history, 200)), ["/dev/sdb"])
        data["serial_number"] = "two"
        report = smart_report(history, 300)
        self.assertEqual(report["/dev/sdb"]["state"], "OK")
        self.assertEqual(list(report), ["/dev/sdb"])
        self.assertIn("serial:one", history)
        smart_report(history, 300 + 30 * monitor.DAY)
        self.assertNotIn("serial:one", history)

    @patch("disk_monitor.scan", side_effect=OSError)
    def test_failed_scan_preserves_history(self, scan):
        history = {"serial:one": {"label": "/dev/sda", "seen": 100}}
        report = smart_report(history, 200)
        self.assertIn("serial:one", history)
        self.assertEqual(report["SMART"]["state"], "UNKNOWN")

    @patch("disk_monitor.read_device", side_effect=OSError)
    @patch("disk_monitor.scan")
    def test_controller_slots_are_distinct(self, scan, read):
        scan.return_value = [
            {"name": "/dev/bus/1", "type": f"sat+megaraid,{slot}"} for slot in (8, 10)
        ]
        report = smart_report({}, 100)
        self.assertEqual(len(report), 2)
        self.assertTrue(all(entry["state"] == "UNKNOWN" for entry in report.values()))
