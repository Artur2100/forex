import unittest
from datetime import datetime, timezone

from fia.signal_freshness import signal_freshness_line, signal_age_minutes


class SignalFreshnessTests(unittest.TestCase):
    def test_freshness_is_measured_from_candle_close(self):
        now = datetime(2026, 12, 2, 12, 10, tzinfo=timezone.utc)
        # H1 candle opened at 11:00 and closed at 12:00: signal age is 10 min.
        line = signal_freshness_line("2026-12-02T11:00:00+00:00", 60, now)
        self.assertIn("🟡 ДОПУСТИМЫЙ", line)
        self.assertIn("10 мин", line)

    def test_old_signal_is_marked_stale(self):
        now = datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc)
        line = signal_freshness_line("2026-12-02T11:00:00+00:00", 60, now)
        self.assertIn("🔴 УСТАРЕВШИЙ", line)
        self.assertIn("1 ч", line)

    def test_signal_age_helper_uses_closed_candle_time(self):
        now = datetime(2026, 12, 2, 12, 10, tzinfo=timezone.utc)
        self.assertEqual(signal_age_minutes("2026-12-02T11:00:00+00:00", 60, now), 10)

    def test_future_close_is_not_negative(self):
        now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
        line = signal_freshness_line("2026-12-02T11:00:00+00:00", 60, now)
        self.assertIn("0 мин", line)
        self.assertIn("🟢 СВЕЖИЙ", line)


if __name__ == "__main__":
    unittest.main()
