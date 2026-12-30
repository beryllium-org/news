import unittest

from smart_metrics import assess


def ata(*attrs, **extra):
    data = {
        "smart_status": {"passed": True},
        "model_name": "Drive",
        "serial_number": "S1",
        "ata_smart_attributes": {
            "table": [
                {"id": i, "name": name, "raw": {"value": value}}
                for i, name, value in attrs
            ]
        },
    }
    data.update(extra)
    return data


class SmartMetricsTests(unittest.TestCase):
    def test_identity_and_healthy(self):
        entry, counters = assess(ata(), 0, "sat", {})
        self.assertEqual(
            entry, {"state": "OK", "reasons": [], "model": "Drive", "serial": "S1"}
        )
        self.assertEqual(counters, {})

    def test_status_and_exit_bits(self):
        for bit in range(3, 8):
            with self.subTest(bit=bit):
                self.assertEqual(assess(ata(), 1 << bit, "sat", {})[0]["state"], "CRIT")
        for device, expected in [
            ("sat", "UNKNOWN"),
            ("megaraid,0", "OK"),
            ("sat+megaraid,0", "OK"),
        ]:
            self.assertEqual(assess(ata(), 4, device, {})[0]["state"], expected)
        self.assertEqual(assess(ata(), 1, "sat", {})[0]["state"], "UNKNOWN")
        self.assertEqual(assess({}, 0, "sat", {})[0]["state"], "UNKNOWN")
        self.assertEqual(
            assess(ata(smart_status={"passed": False}), 0, "sat", {})[0]["state"],
            "CRIT",
        )

    def test_ata_matching_and_escalation(self):
        for ident, name, initial in [
            (5, "Reallocated_Sector_Ct", "WARN"),
            (10, "Spin_Retry_Count", "WARN"),
            (187, "Reported_Uncorrect", "WARN"),
            (197, "Current_Pending_Sector", "WARN"),
            (184, "End-to-End_Error", "CRIT"),
            (198, "Offline_Uncorrectable", "CRIT"),
        ]:
            with self.subTest(id=ident):
                data = ata((ident, name, 1))
                entry, counters = assess(data, 0, "sat", {})
                self.assertEqual(entry["state"], initial)
                self.assertEqual(
                    assess(ata((ident, name, 2)), 0, "sat", counters)[0]["state"],
                    "CRIT",
                )
                self.assertEqual(
                    assess(ata((ident, "Other", 2)), 0, "sat", {})[0]["state"], "OK"
                )

    def test_crc_only_warns_on_increase_with_advice(self):
        data = ata((199, "UDMA_CRC_Error_Count", 4))
        entry, counters = assess(data, 0, "sat", {})
        self.assertEqual(entry["state"], "OK")
        entry, _ = assess(ata((199, "UDMA_CRC_Error_Count", 5)), 0, "sat", counters)
        self.assertEqual(entry["state"], "WARN")
        self.assertIn("cable", " ".join(entry["reasons"]).lower())

    def test_nvme_log(self):
        def nv(**values):
            return {
                "smart_status": {"passed": True},
                "nvme_smart_health_information_log": values,
            }

        for values, expected in [
            ({"critical_warning": 1}, "CRIT"),
            ({"percentage_used": 80}, "WARN"),
            ({"percentage_used": 100}, "CRIT"),
            ({"available_spare": 9, "available_spare_threshold": 10}, "CRIT"),
            ({"media_errors": 1}, "WARN"),
        ]:
            self.assertEqual(assess(nv(**values), 0, "nvme", {})[0]["state"], expected)
        _, counters = assess(nv(media_errors=1), 0, "nvme", {})
        self.assertEqual(
            assess(nv(media_errors=2), 0, "nvme", counters)[0]["state"], "CRIT"
        )

    def test_controller_temperature_limits(self):
        data = ata(
            temperature={"current": 65, "op_limit_max": 75, "critical_limit_max": 82}
        )
        self.assertEqual(assess(data, 0, "nvme", {})[0]["state"], "OK")
        data["temperature"]["current"] = 75
        self.assertEqual(assess(data, 0, "nvme", {})[0]["state"], "WARN")
        data["temperature"]["current"] = 82
        self.assertEqual(assess(data, 0, "nvme", {})[0]["state"], "CRIT")

    def test_temperature_and_retaining_stronger_findings(self):
        data = ata(temperature={"current": 51, "drive_trip": 70})
        self.assertEqual(assess(data, 0, "sat", {})[0]["state"], "OK")
        data["temperature"]["current"] = 65
        self.assertEqual(assess(data, 0, "sat", {})[0]["state"], "WARN")
        data["temperature"]["current"] = 70
        self.assertEqual(assess(data, 0, "sat", {})[0]["state"], "CRIT")
        self.assertEqual(
            assess(ata(temperature={"current": 60}), 0, "sat", {})[0]["state"], "CRIT"
        )
        entry, _ = assess(
            ata((184, "End-to-End_Error", 1), smart_status={}), 1, "sat", {}
        )
        self.assertEqual(entry["state"], "CRIT")
        self.assertGreaterEqual(len(entry["reasons"]), 2)


if __name__ == "__main__":
    unittest.main()
