import csv
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from zhilan_cycling_analysis import analyze, read_fit
from zhilan_cycling_analysis.fit import crc, raw_messages

PROJECT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_synthetic_activity_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            activity = root / "activity.fit"
            report = root / "report.json"
            records = root / "records.csv"
            generate = PROJECT / "examples" / "generate_synthetic_fit.py"
            subprocess.run([sys.executable, str(generate), str(activity)], check=True)
            again = root / "again.fit"
            subprocess.run([sys.executable, str(generate), str(again)], check=True)
            self.assertEqual(activity.read_bytes(), again.read_bytes())

            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "zhilan_cycling_analysis",
                    str(activity),
                    "--ftp",
                    "250",
                    "--window",
                    "0",
                    "1200",
                    "--output",
                    str(report),
                    "--csv",
                    str(records),
                ],
                check=True,
            )
            result = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(result["decoder"], "native_limited_crc_verified")
            self.assertEqual(result["schema_version"], 1)
            self.assertEqual(result["record_summary"]["power_samples"], 1484)
            self.assertEqual(result["record_summary"]["contiguous_segments"], 3)
            self.assertEqual(result["device_session"]["total_timer_time"], 1485)
            self.assertEqual(len(result["laps"]), 2)
            self.assertEqual(result["record_summary"]["mmp_contiguous_w"]["60"], 240)
            self.assertAlmostEqual(
                result["selected_window"]["decoupling"]["value_pct"],
                100 * (1 - 130 / 135),
            )
            self.assertEqual(result["short_gap_sensitivity"]["inserted_rows"], 1)
            self.assertIsNone(
                result["short_gap_sensitivity"]["estimated"]["tss_estimate"]
            )
            with records.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(
                    reader.fieldnames,
                    [
                        "elapsed_s",
                        "power",
                        "heart_rate",
                        "cadence",
                        "speed",
                        "distance",
                    ],
                )
                rows = {float(row["elapsed_s"]): row for row in reader}
            self.assertEqual(len(rows), 1484)
            self.assertNotIn(1200, rows)
            self.assertNotIn(1300, rows)
            self.assertEqual(float(rows[1215]["power"]), 0)
            self.assertEqual(
                result["record_summary"]["tss_estimate"],
                analyze(read_fit(activity), ftp=250)["record_summary"]["tss_estimate"],
            )

            alias = root / "input-alias.fit"
            os.link(activity, alias)
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "zhilan_cycling_analysis",
                    str(activity),
                    "--output",
                    str(alias),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 2)
            self.assertIn("distinct files", completed.stderr)
            self.assertEqual(activity.read_bytes(), again.read_bytes())

    def test_crc_standard_check_value(self):
        self.assertEqual(crc(b"123456789"), 0xBB3D)

    def test_big_endian_and_skip_developer_bytes(self):
        definition = b"\x60\x00\x01" + struct.pack(">HB", 20, 2)
        fields = bytes([253, 4, 134, 7, 2, 132, 1, 3, 3, 0])
        payload = definition + fields + struct.pack(">BIH", 0, 63, 275) + b"abc"
        header = struct.pack("<BBHI4s", 12, 0x20, 100, len(payload), b".FIT")
        body = header + payload
        frame = body + struct.pack("<H", crc(body))
        self.assertEqual(raw_messages(frame)[20], [{253: 63, 7: 275}])
        with self.assertRaisesRegex(ValueError, "chained FIT"):
            raw_messages(frame * 2)

    def test_non_cycling_and_nonfinite_window_rejected(self):
        messages = {
            "record_mesgs": [{"timestamp": 0, "power": 200}],
            "session_mesgs": [{"sport": 1}],
        }
        with self.assertRaisesRegex(ValueError, "not cycling"):
            analyze(messages)
        messages["session_mesgs"][0]["sport"] = 2
        with self.assertRaisesRegex(ValueError, "window"):
            analyze(messages, window=(0, float("inf")))

    def test_device_field_allowlist_and_invalid_lap(self):
        messages = {
            "record_mesgs": [
                {
                    "timestamp": 4000,
                    "speed": 5,
                    "enhanced_speed": None,
                    "position_lat": "synthetic marker",
                }
            ],
            "session_mesgs": [
                {
                    "sport": 2,
                    "avg_power": "synthetic marker",
                    "serial_number": "synthetic marker",
                    "timestamp": 4000,
                }
            ],
            "lap_mesgs": [{"start_time": 4000, "timestamp": 3999}],
            "_decoder": "synthetic marker",
        }
        result = analyze(messages)
        self.assertEqual(result["device_session"], {"sport": 2})
        self.assertEqual(result["decoder"], "provided_messages")
        self.assertEqual(result["record_summary"]["avg_speed_sample"], 5)
        self.assertEqual(result["laps"], [])
        self.assertEqual(
            result["lap_time_notes"], [{"lap": 1, "status": "invalid_interval"}]
        )
