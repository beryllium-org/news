import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import storage_arrays as arrays


class ArrayReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.mdstat = self.root / "mdstat"
        self.mdstat.write_text("Personalities :\n")
        self.md = self.root / "block"
        self.btrfs = self.root / "btrfs"
        self.md.mkdir()
        self.btrfs.mkdir()
        for name, value in [
            ("MDSTAT", self.mdstat),
            ("BLOCK_SYSFS", self.md),
            ("BTRFS_SYSFS", self.btrfs),
        ]:
            p = patch.object(arrays, name, value)
            p.start()
            self.addCleanup(p.stop)

    def report(self, commands=None):
        commands = commands or {}

        def which(name):
            return name if name in commands else None

        def run(argv, **kwargs):
            value = commands[argv[0]]
            if isinstance(value, Exception):
                raise value
            return subprocess.CompletedProcess(argv, 0, value, "")

        with patch.object(arrays.shutil, "which", side_effect=which), patch.object(
            arrays.subprocess, "run", side_effect=run
        ):
            return arrays.array_report()

    def test_absent_hardware_is_silent(self):
        self.assertEqual(self.report(), {})

    def test_md_degraded_and_failed_members(self):
        self.mdstat.write_text(
            "md0 : active raid1 sda1[0] sdb1[1](F)\n      100 blocks [2/1] [U_]\n"
        )
        p = self.md / "md0" / "md"
        p.mkdir(parents=True)
        (p / "degraded").write_text("1\n")
        entry = self.report()["md:md0"]
        self.assertEqual(entry["state"], "CRIT")
        self.assertGreaterEqual(len(entry["reasons"]), 2)

    def test_md_missing_sysfs_does_not_hide_mdstat_degradation(self):
        self.mdstat.write_text("md1 : active raid1 sda[0]\n  100 blocks [2/1] [U_]\n")
        self.assertEqual(self.report()["md:md1"]["state"], "CRIT")

    def test_btrfs_device_error_counters(self):
        stats = self.btrfs / "uuid" / "devinfo" / "1" / "error_stats"
        stats.mkdir(parents=True)
        (stats / "write_errs").write_text("2\n")
        (stats / "read_errs").write_text("0\n")
        entry = self.report()["btrfs:uuid:1"]
        self.assertEqual(entry["state"], "WARN")
        self.assertIn("write_errs", " ".join(entry["reasons"]))

    def test_btrfs_compact_sysfs_error_stats(self):
        stats = self.btrfs / "uuid" / "devinfo" / "2" / "error_stats"
        stats.parent.mkdir(parents=True)
        stats.write_text("0 1 0 0 0\n")
        entry = self.report()["btrfs:uuid:2"]
        self.assertEqual(entry["state"], "WARN")
        self.assertIn("read_errs", " ".join(entry["reasons"]))

    def test_missing_btrfs_member_overrides_clean_counters(self):
        device = self.btrfs / "uuid" / "devinfo" / "1"
        device.mkdir(parents=True)
        (device / "missing").write_text("1\n")
        (device / "error_stats").write_text("read_errs 0\n")
        self.assertEqual(self.report()["btrfs:uuid:1"]["state"], "CRIT")

    def test_malformed_array_reports(self):
        report = self.report({"storcli": '{"Controllers":[{}]}', "zpool": "unexpected"})
        self.assertEqual(report["megaraid"]["state"], "UNKNOWN")
        self.assertEqual(report["zfs"]["state"], "UNKNOWN")

    def test_btrfs_kernel_error_stats(self):
        stats = self.btrfs / "uuid" / "devinfo" / "3" / "error_stats"
        stats.parent.mkdir(parents=True)
        stats.write_text(
            "write_errs 0\nread_errs 0\nflush_errs 0\ncorruption_errs 2\ngeneration_errs 0\n"
        )
        self.assertEqual(
            self.report()["btrfs:uuid:3"]["reasons"], ["corruption_errs: 2"]
        )

    def test_storcli_virtual_drive_states(self):
        data = {
            "Controllers": [
                {
                    "Command Status": {"Status": "Success", "Controller": 0},
                    "Response Data": {
                        "VD LIST": [
                            {"DG/VD": "0/0", "State": "Optl"},
                            {"DG/VD": "1/1", "State": "Dgrd"},
                        ]
                    },
                }
            ]
        }
        report = self.report({"storcli": json.dumps(data)})
        self.assertEqual(report["megaraid:0:0/0"]["state"], "OK")
        self.assertEqual(report["megaraid:0:1/1"]["state"], "CRIT")

    def test_zpool_and_independent_command_failure(self):
        report = self.report(
            {
                "storcli": subprocess.TimeoutExpired("storcli", 2),
                "zpool": "tank\tDEGRADED\nbackup\tONLINE\n",
            }
        )
        self.assertEqual(report["zfs:tank"]["state"], "CRIT")
        self.assertEqual(report["zfs:backup"]["state"], "OK")

    def test_failed_queries_are_not_silent(self):
        report = self.report({"storcli": "not JSON", "zpool": OSError()})
        self.assertEqual(report["megaraid"]["state"], "UNKNOWN")
        self.assertEqual(report["zfs"]["state"], "UNKNOWN")

    def test_unknown_zpool_state_is_not_healthy(self):
        self.assertEqual(
            self.report({"zpool": "tank\tMYSTERY\n"})["zfs:tank"]["state"], "UNKNOWN"
        )


if __name__ == "__main__":
    unittest.main()
