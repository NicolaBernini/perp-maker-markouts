"""Clock and quote-age sensitivity on the identical BTCUSDT inputs."""
import argparse
from bisect import bisect_left
import json
from math import isclose, isfinite
from pathlib import Path

from markouts import DAYS, HORIZONS, US, Quotes, components, quote_mid, rows, source

CLOCKS = ("timestamp", "local_timestamp")
AGES = (500, 100)
CASES = tuple(f"{clock}_{age}ms" for clock in CLOCKS for age in AGES)


class Means:
    def __init__(self):
        self.n = 0
        self.totals = [[0.0] * 3 for _ in HORIZONS]

    def add(self, values):
        self.n += 1
        for sums, row in zip(self.totals, values):
            for i, v in enumerate(row):
                sums[i] += v

    def summary(self, denominator):
        return {"retained": self.n,
                "coverage_pct": 100 * self.n / denominator if denominator else None,
                "means": [
                    {"seconds": h, **dict(zip(("capture_bps", "mid_move_bps", "markout_bps"),
                                             (v / self.n if self.n else None for v in sums)))}
                    for h, sums in zip(HORIZONS, self.totals)
                ]}


def snapshot_path(quotes, t):
    mids = []
    max_age = 0
    for target in (t, *(t + h * US for h in HORIZONS)):
        i = bisect_left(quotes.times, target) - 1
        if i < 0 or target > quotes.times[-1]:
            return None
        age = target - quotes.times[i]
        mid = quotes.mids[i]
        if age > AGES[0] * 1000 or not isfinite(mid):
            return None
        max_age = max(max_age, age)
        mids.append(mid)
    return max_age, mids


def evaluate(books, trades):
    all_cases = {case: Means() for case in CASES}
    common_cases = {case: Means() for case in CASES}
    n = 0
    for trade in trades:
        n += 1
        side = trade["side"]
        if side not in ("buy", "sell"):
            continue
        try:
            p = float(trade["price"])
        except (ValueError, TypeError):
            continue
        if not isfinite(p) or p <= 0:
            continue
        observations = {}
        for clock in CLOCKS:
            try:
                t = int(trade[clock])
            except (ValueError, TypeError):
                continue
            path = snapshot_path(books[clock], t)
            if path is None:
                continue
            max_age, (pre, *post) = path
            values = [components(side, p, pre, x) for x in post]
            for age in AGES:
                if max_age <= age * 1000:
                    case = f"{clock}_{age}ms"
                    all_cases[case].add(values)
                    observations[case] = values
        if len(observations) == len(CASES):
            for case, values in observations.items():
                common_cases[case].add(values)
    return {"trades": n,
            "per_case": {k: v.summary(n) for k, v in all_cases.items()},
            "common_cohort": {k: v.summary(n) for k, v in common_cases.items()}}


def assert_baseline(result, expected):
    by_date = {d["date"]: d for d in expected["days"]}
    for day in result["days"]:
        ref = by_date[day["date"]]
        base = day["per_case"]["timestamp_500ms"]
        if day["inputs"] != ref["inputs"] or day["trades"] != ref["counts"]["trades"]:
            raise ValueError(f"{day['date']}: input fingerprint or trade count differs from baseline")
        if base["retained"] != ref["counts"]["retained"] or any(
            not isclose(observed[k], expected_row[k], abs_tol=1e-10)
            for observed, expected_row in zip(base["means"], ref["means"], strict=True)
            for k in ("capture_bps", "mid_move_bps", "markout_bps")
        ):
            raise ValueError(f"{day['date']}: baseline results did not reproduce")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("out/sensitivity.json"))
    parser.add_argument("--baseline", type=Path, default=Path("results/summary.json"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--manifest", type=Path, default=Path("inputs.json"))
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    days = []
    for day in DAYS:
        quote_file, qm = source("quotes", day, args.data_dir, args.download, manifest[day]["quotes"])
        trade_file, tm = source("trades", day, args.data_dir, args.download, manifest[day]["trades"])
        books = {clock: Quotes((int(r[clock]), quote_mid(r["bid_price"], r["ask_price"]))
                               for r in rows(quote_file)) for clock in CLOCKS}
        result = evaluate(books, rows(trade_file))
        days.append({"date": day, "inputs": {"quotes": qm, "trades": tm}, **result})
        print(day, flush=True)
        for group in ("per_case", "common_cohort"):
            for name, stat in result[group].items():
                print(group, name, stat["retained"], round(stat["coverage_pct"], 5),
                      [tuple(round(m[key], 5) for key in ("capture_bps", "markout_bps"))
                       for m in stat["means"]], flush=True)
    artifact = {"quote_age_ms": AGES, "clock_columns": CLOCKS, "days": days}
    assert_baseline(artifact, json.loads(args.baseline.read_text(encoding="utf-8")))
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    print("Both input fingerprints and 500 ms exchange-clock baselines reproduced.", flush=True)


if __name__ == "__main__":
    main()
