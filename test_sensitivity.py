import unittest

from markouts import HORIZONS, Quotes
from sensitivity import evaluate


class SensitivityTests(unittest.TestCase):
    def test_stricter_sample_vs_same_trades_and_clock_switch(self):
        us = 1_000_000
        target = 10 * us
        arrival = 100 * us
        later = 100 * us
        event_ticks, arrival_ticks = [], []
        for offset in (0, *(h * us for h in HORIZONS)):
            event_ticks.extend([(target + offset - 50_000, 100),
                                (target + later + offset - 150_000, 101)])
            arrival_ticks.extend([(arrival + offset - 50_000, 99),
                                  (arrival + later + offset - 50_000, 100)])
        event_ticks.append((target + later + 31 * us, 101))
        arrival_ticks.append((arrival + later + 31 * us, 100))
        trades = [{"timestamp": str(target), "local_timestamp": str(arrival),
                   "side": "sell", "price": "99"},
                  {"timestamp": str(target + later), "local_timestamp": str(arrival + later),
                   "side": "sell", "price": "98"}]
        out = evaluate({"timestamp": Quotes(event_ticks), "local_timestamp": Quotes(arrival_ticks)}, trades)
        self.assertEqual(out["per_case"]["timestamp_500ms"]["retained"], 2)
        self.assertEqual(out["per_case"]["timestamp_100ms"]["retained"], 1)
        self.assertEqual(out["per_case"]["local_timestamp_100ms"]["retained"], 2)
        self.assertTrue(all(case["retained"] == 1 for case in out["common_cohort"].values()))
        self.assertEqual(out["common_cohort"]["timestamp_500ms"]["means"][0]["markout_bps"], 100)
        self.assertEqual(out["common_cohort"]["local_timestamp_500ms"]["means"][0]["markout_bps"], 0)
