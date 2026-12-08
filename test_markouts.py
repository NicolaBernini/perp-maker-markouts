import unittest

from markouts import HORIZONS, Quotes, components, quote_mid, sample


class MarkoutTests(unittest.TestCase):
    def test_sign_and_identity(self):
        for taker, fill, post in [("sell", 99, 98), ("buy", 101, 102)]:
            capture, move, net = components(taker, fill, 100, post)
            self.assertEqual((capture, move, net), (100, -200, -100))
            self.assertAlmostEqual(capture + move, net)

    def test_strict_backward_and_historic_ties(self):
        q = Quotes([(100, 10), (110, 30), (100, 11), (120, 40)])
        self.assertEqual(q.mid_before(110, 20), (11, None))
        self.assertEqual(q.mid_before(105, 20), (11, None))
        self.assertEqual(q.mid_before(100, 20), (None, "outside_quote_window"))
        self.assertEqual(q.mid_before(121, 20), (None, "outside_quote_window"))

    def test_do_not_carry_through_invalid_or_stale_quote(self):
        q = Quotes([(100, 10), (110, quote_mid("12", "11")), (150, 15)])
        self.assertEqual(q.mid_before(120, 25), (None, "invalid_quote"))
        self.assertEqual(q.mid_before(145, 25), (None, "stale_quote"))
        self.assertEqual(q.mid_before(105, 5), (10, None))

    def test_common_cohort_and_no_horizon_tie_lookahead(self):
        t = 10_000_000
        ticks = [(t - 1, 100), (t, 101)]
        for h in HORIZONS:
            ticks += [(t + h*1_000_000 - 1, 99), (t + h*1_000_000, 110)]
        q = Quotes(ticks)
        counts, vals = sample(q, [
            {"timestamp": str(t), "side": "sell", "price": "99"},
            {"timestamp": str(t+2), "side": "sell", "price": "100"},
            {"timestamp": str(t), "side": "unknown", "price": "99"},
        ], 500_000)
        self.assertEqual(counts, {"trades": 3, "retained": 1, "invalid_trade": 1,
                                  "post_30s_outside_quote_window": 1})
        self.assertTrue(all(v["markout_bps"] == 0 and v["capture_bps"] == 100 for v in vals))

    def test_cli_writes_summary_and_chart(self):
        import gzip
        import json
        from pathlib import Path
        import subprocess
        import sys
        from tempfile import TemporaryDirectory
        from markouts import DAYS, VENUE, SYMBOL, fingerprint, sample_url

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for day in DAYS:
                stub = f"{day}_{SYMBOL}.csv.gz"
                with gzip.open(root / f"{VENUE}_trades_{stub}", "wt", encoding="utf-8") as f:
                    f.write("exchange,symbol,timestamp,side,price\n")
                    f.write(f"{VENUE},{SYMBOL},10000000,sell,99\n")
                with gzip.open(root / f"{VENUE}_quotes_{stub}", "wt", encoding="utf-8") as f:
                    f.write("exchange,symbol,timestamp,bid_price,ask_price\n")
                    for t in (9_999_999, 10_999_999, 14_999_999, 39_999_999, 40_000_000):
                        f.write(f"{VENUE},{SYMBOL},{t},99,101\n")
            manifest = {
                day: {kind: fingerprint(root / f"{VENUE}_{kind}_{day}_{SYMBOL}.csv.gz",
                                        sample_url(kind, day))
                      for kind in ("quotes", "trades")}
                for day in DAYS
            }
            manifest_file = root / "manifest.json"
            manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
            out = root / "out"
            cmd = [sys.executable, "markouts.py", "--data-dir", str(root),
                   "--out-dir", str(out), "--manifest", str(manifest_file)]
            subprocess.run(cmd, check=True, capture_output=True)
            result = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(len(result["days"]), 2)
            self.assertEqual(result["days"][1]["means"][-1]["markout_bps"], 100)
            self.assertIn("<svg", (out / "markouts.svg").read_text(encoding="utf-8"))

            changed = root / f"{VENUE}_trades_{DAYS[0]}_{SYMBOL}.csv.gz"
            changed.write_bytes(bytes(len(changed.read_bytes())))
            rejected = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("input does not match the manifest", rejected.stderr)
