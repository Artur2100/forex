import unittest
from datetime import datetime, timezone

import pandas as pd

from fia.journal import can_alert, update_outcomes


class JournalShadowTests(unittest.TestCase):
    def test_inverse_shadow_path_is_recorded_separately(self):
        now = pd.Timestamp.now(tz="UTC").floor("h")
        entry_stamp = now - pd.Timedelta(hours=2)
        bar_stamp = now - pd.Timedelta(hours=1)
        entry_time = entry_stamp.isoformat()
        rows = [{
            "id": f"EUR/USD|SHORT|{entry_time}",
            "symbol": "EUR/USD",
            "direction": "SHORT",
            "entry": "100",
            "sl": "102",
            "tp": "96",
            "status": "OPEN",
            "outcome_r": "",
            "resolved_utc": "",
            "bars_to_resolution": "",
            "inverse_status": "OPEN",
            "inverse_outcome_r": "",
            "notes": "",
        }]
        frame = pd.DataFrame(
            [{"open": 100, "high": 101, "low": 95, "close": 96}],
            index=pd.DatetimeIndex([bar_stamp]),
        )
        update_outcomes(rows, {"EUR/USD": {"H1": frame}})
        self.assertEqual(rows[0]["status"], "TP_HIT")
        self.assertEqual(rows[0]["inverse_status"], "SL_HIT")
        self.assertEqual(rows[0]["outcome_r"], "2.00")
        self.assertEqual(rows[0]["inverse_outcome_r"], "-1.0")

    def test_open_alert_blocks_another_signal_on_same_pair(self):
        self.assertFalse(can_alert([{"symbol": "EUR/USD", "status": "OPEN"}], "EUR/USD"))
        self.assertTrue(can_alert([{"symbol": "GBP/USD", "status": "OPEN"}], "EUR/USD"))

    def test_recent_stop_triggers_cooldown(self):
        now = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
        rows = [{
            "symbol": "EUR/USD",
            "status": "SL_HIT",
            "resolved_utc": "2026-12-08T09:00:00+00:00",
        }]
        self.assertFalse(can_alert(rows, "EUR/USD", now=now))
        self.assertTrue(can_alert(rows, "EUR/USD", now=datetime(2026, 12, 8, 14, tzinfo=timezone.utc)))


if __name__ == "__main__":
    unittest.main()
