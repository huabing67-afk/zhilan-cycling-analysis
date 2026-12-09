import unittest

from zhilan_cycling_analysis import analyze as analysis


def messages(powers, hrs=None, timer=None):
    return {
        "record_mesgs": [
            {"timestamp": i, "power": p, "heart_rate": hrs[i] if hrs else 140}
            for i, p in enumerate(powers)
        ],
        "session_mesgs": [
            {"total_timer_time": timer if timer is not None else len(powers)}
        ],
    }


class MetricsTests(unittest.TestCase):
    def test_constant_power(self):
        r = analysis(messages([200] * 3600), 200, 80)["record_summary"]
        self.assertEqual(r["avg_power_sample_w"], 200)
        self.assertAlmostEqual(r["np_contiguous_estimate_w"], 200)
        self.assertAlmostEqual(r["tss_estimate"], 100)
        self.assertEqual(r["work_1s_samples_kj"], 720)
        self.assertEqual(r["mmp_contiguous_w"]["3600"], 200)

    def test_zero_is_not_missing(self):
        r = analysis(messages([100, 0, None, 200]))["record_summary"]
        self.assertEqual(r["power_samples"], 3)
        self.assertEqual(r["avg_power_sample_w"], 100)
        self.assertIsNone(r["mmp_contiguous_w"]["5"])

    def test_gap_blocks_mmp(self):
        r = analysis(
            {
                "record_mesgs": [
                    {"timestamp": i, "power": 100} for i in [0, 1, 2, 10, 11, 12]
                ]
            }
        )["record_summary"]
        self.assertEqual(r["contiguous_segments"], 2)
        self.assertIsNone(r["mmp_contiguous_w"]["5"])

    def test_pause(self):
        m = messages([100] * 100, timer=80)
        m["event_mesgs"] = [
            {"timestamp": 30, "event": "timer", "event_type": "stop_all"},
            {"timestamp": 50, "event": "timer", "event_type": "start"},
        ]
        r = analysis(m)["record_summary"]
        self.assertEqual(r["active_record_count"], 80)
        self.assertEqual(r["contiguous_segments"], 2)

    def test_np_rolling(self):
        r = analysis(messages([100] * 30 + [300] * 30))["record_summary"]
        expected = (
            sum(((100 * (30 - i) + 300 * i) / 30) ** 4 for i in range(31)) / 31
        ) ** 0.25
        self.assertAlmostEqual(r["np_contiguous_estimate_w"], expected)

    def test_missing_coverage_suppresses_tss(self):
        r = analysis(messages([200] * 300 + [None] * 300), 200)["record_summary"]
        self.assertIsNone(r["tss_estimate"])

    def test_decoupling(self):
        r = analysis(
            messages([150] * 1200, [120] * 600 + [132] * 600), window=(0, 1200)
        )["selected_window"]["decoupling"]
        self.assertAlmostEqual(r["value_pct"], 100 * (1 - 120 / 132))

    def test_lap_and_no_gps(self):
        m = messages([100] * 100)
        m["record_mesgs"][0]["position_lat"] = "synthetic marker"
        m["lap_mesgs"] = [{"start_time": 10, "timestamp": 50, "total_timer_time": 40}]
        r = analysis(m)
        self.assertEqual(r["laps"][0]["records"]["active_record_count"], 40)
        self.assertNotIn("position_lat", str(r))

    def test_multi_session_rejected(self):
        m = messages([100] * 10)
        m["session_mesgs"] *= 2
        with self.assertRaises(ValueError):
            analysis(m)


if __name__ == "__main__":
    unittest.main()
