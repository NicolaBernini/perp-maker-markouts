import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import replicate_2026 as r


def row(day, cohort, value):
    return {"date": day, "cohort": cohort, "means": [{"seconds": 1, "markout_bps": value}]}


class ReplicationTests(unittest.TestCase):
    def test_calendar_and_reference(self):
        self.assertEqual(len(r.DAYS), 12)
        self.assertEqual(r.DAYS[0], "2026-01-01")
        self.assertEqual(r.DAYS[-1], "2026-12-01")
        self.assertEqual(set(r.m.DAYS), {"2026-10-01", "2026-11-01"})

    def test_equal_day_weight_and_no_reference_leak(self):
        rows = [row("2026-01-01", "new", -2), row("2026-02-01", "new", 1),
                row("2026-03-01", "new", 0), row("2026-11-01", "reference", -99)]
        self.assertEqual(r.summarize(rows), {"sessions": 3, "negative_1s": 1,
                                             "zero_1s": 1, "median_1s_bps": 0})

    def test_chart_marks_missing_and_reference_days(self):
        chart = r.render_svg([row("2026-10-01", "reference", -0.5)])
        self.assertIn("v0.1 reference", chart)
        self.assertIn("missing", chart)
        self.assertIn("2026-10-01: -0.5000 bps", chart)

    def test_download_uses_pinned_manifest(self):
        day = "2026-01-01"
        rec = next(row["quotes"] for row in r.json.loads(r.MANIFEST.read_text(encoding="utf-8"))["days"] if row["date"] == day)
        expected = {key: rec[key] for key in ("url", "sha256", "bytes")}
        with patch.object(r.m, "source", side_effect=HTTPError(rec["url"], 404, "", None, None)) as source:
            with self.assertRaises(FileNotFoundError):
                r.fetch_input("quotes", day, None, True)
            source.assert_called_once_with("quotes", day, None, True, expected)
        with patch.object(r.m, "source", side_effect=HTTPError(rec["url"], 403, "", None, None)):
            with self.assertRaises(HTTPError):
                r.fetch_input("quotes", day, None, True)
