import struct
import tempfile
import unittest
from pathlib import Path

from zhilan_cycling_analysis import analyze as analysis
from zhilan_cycling_analysis.analysis import timestamp
from zhilan_cycling_analysis.diagnostics import balance, interpolate_short, repair_laps
from zhilan_cycling_analysis.fit import crc, raw_messages, read_fit, value


def fit_bytes(payload):
    header = struct.pack("<BBHI4s", 12, 0x20, 100, len(payload), b".FIT")
    body = header + payload
    return body + struct.pack("<H", crc(body))


def definition(local, glob, fields):
    return (
        bytes([0x40 | local, 0, 0])
        + struct.pack("<HB", glob, len(fields))
        + b"".join(bytes(f) for f in fields)
    )


class UpgradeTests(unittest.TestCase):
    def test_native_decode(self):
        payload = (
            definition(0, 20, [(253, 4, 134), (7, 2, 132)])
            + bytes([0])
            + struct.pack("<IH", 1000, 200)
            + bytes([0x80 | (1001 & 31)])
            + struct.pack("<H", 210)
        )
        payload += (
            definition(1, 18, [(8, 4, 134), (20, 2, 132)])
            + bytes([1])
            + struct.pack("<IH", 2000, 205)
        )
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "test.fit"
            p.write_bytes(fit_bytes(payload))
            m = read_fit(p)
        self.assertEqual([r["power"] for r in m["record_mesgs"]], [200, 210])
        self.assertEqual(
            m["record_mesgs"][1]["timestamp"] - m["record_mesgs"][0]["timestamp"], 1
        )
        self.assertEqual(analysis(m)["device_session"]["avg_power"], 205)

    def test_crc_reject(self):
        b = bytearray(fit_bytes(b""))
        b[-1] ^= 1
        with self.assertRaises(ValueError):
            raw_messages(b)

    def test_invalid_and_signed(self):
        self.assertIsNone(value(b"\xff\xff", 132, "<"))
        self.assertEqual(value(b"\xfd", 1, "<"), -3)

    def test_lap_repair(self):
        m = {
            "lap_mesgs": [
                {"start_time": 100, "timestamp": 100, "total_elapsed_time": 10},
                {"start_time": 110, "timestamp": 100, "total_elapsed_time": 15},
            ]
        }
        corrected, notes = repair_laps(m, timestamp)
        self.assertEqual([x["timestamp"] for x in corrected["lap_mesgs"]], [110, 125])
        self.assertEqual(len(notes), 2)
        self.assertEqual(m["lap_mesgs"][0]["timestamp"], 100)

    def test_lap_conflict(self):
        m = {
            "lap_mesgs": [
                {"start_time": 100, "timestamp": 100, "total_elapsed_time": 30},
                {"start_time": 110, "timestamp": 120, "total_elapsed_time": 10},
            ]
        }
        corrected, notes = repair_laps(m, timestamp)
        self.assertNotIn("timestamp", corrected["lap_mesgs"][0])

    def test_balance_flags(self):
        self.assertEqual(
            balance(0x8000 | 5449), {"left_pct": 45.51, "right_pct": 54.49}
        )
        self.assertEqual(balance(4600), {"left_pct": 46.0, "right_pct": 54.0})
        self.assertIsNone(balance(0x3FFF))

    def test_short_gap(self):
        r = [
            {"t": 0, "power": 100},
            {"t": 2, "power": 200},
            {"t": 5, "heart_rate": 150},
            {"t": 10, "power": 100},
        ]
        out, n = interpolate_short(r, [])
        self.assertEqual(n, 3)
        self.assertEqual(out[1]["power"], 150)
        self.assertNotIn("power", out[3])
        self.assertEqual(len(r), 4)

    def test_pause_never_filled(self):
        r = [{"t": 0, "power": 100}, {"t": 3, "power": 200}]
        self.assertEqual(interpolate_short(r, [(1, False), (2, True)])[1], 0)

    def test_tss_discrepancy_preserved(self):
        m = {
            "record_mesgs": [{"timestamp": 0, "power": 100}],
            "session_mesgs": [
                {
                    "total_timer_time": 3600,
                    "intensity_factor": 0.5,
                    "training_stress_score": 20,
                }
            ],
        }
        r = analysis(m)
        self.assertEqual(r["device_tss_check"]["from_device_if_and_timer"], 25)
        self.assertEqual(r["device_session"]["training_stress_score"], 20)


if __name__ == "__main__":
    unittest.main()
