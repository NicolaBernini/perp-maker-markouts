"""Replicate v0.1 BTCUSDT maker markouts across the first UTC day of each month in 2026."""
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path
from statistics import median
from urllib.error import HTTPError, URLError
import argparse
import csv
import json
import math
import time

import markouts as m

DAYS = tuple(f"2026-{month:02}-01" for month in range(1, 13))
KINDS = ("trades", "quotes")
AGE_MS = 500
BASELINE = Path(__file__).resolve().parent / "results" / "summary.json"


MANIFEST = BASELINE.parent / "replication-2026" / "manifest.json"


def fetch_input(kind, day, folder, download):
    records = json.loads(MANIFEST.read_text(encoding="utf-8"))["days"]
    record = next(row[kind] for row in records if row["date"] == day)
    if record["status"] == "not_found":
        return record, None
    if record["status"] != "available":
        raise ValueError(f"Unknown manifest status for {day} {kind}")
    expected = {key: record[key] for key in ("url", "sha256", "bytes")}
    for attempt in range(3):
        try:
            path, info = m.source(kind, day, folder, download, expected)
            return {"status": "available", **info}, path
        except HTTPError as exc:
            if exc.code == 404:
                url = f"https://datasets.tardis.dev/v1/{m.VENUE}/{kind}/{day.replace('-', '/')}/{m.SYMBOL}.csv.gz"
                raise FileNotFoundError(f"Pinned input is no longer available: {url}") from None
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def analyze_day(day, inputs):
    quotes = m.Quotes((int(r["timestamp"]), m.quote_mid(r["bid_price"], r["ask_price"]))
                      for r in m.rows(inputs["quotes"][1]))
    counts, means = m.sample(quotes, m.rows(inputs["trades"][1]), AGE_MS * 1000)
    return {"date": day, "cohort": "reference" if day in m.DAYS else "new",
            "quotes": len(quotes.times), "counts": counts, "means": means}


def check_baseline(day, inputs, result):
    original = next(row for row in json.loads(BASELINE.read_text(encoding="utf-8"))["days"]
                    if row["date"] == day)
    if any(inputs[k][0] != {"status": "available", **original["inputs"][k]} for k in KINDS):
        raise ValueError(f"{day}: v0.1 input fingerprint changed")
    if result["counts"] != original["counts"] or result["quotes"] != original["quotes"]:
        raise ValueError(f"{day}: v0.1 counts changed")
    for new, old in zip(result["means"], original["means"]):
        if any(not math.isclose(new[k], old[k], rel_tol=0, abs_tol=1e-10) for k in old):
            raise ValueError(f"{day}: v0.1 mean changed")


def metric(row, seconds=1):
    return next(x["markout_bps"] for x in row["means"] if x["seconds"] == seconds)


def summarize(rows):
    vals = [metric(row) for row in rows if row["cohort"] == "new"]
    return {"sessions": len(vals), "negative_1s": sum(v < 0 for v in vals),
            "zero_1s": sum(v == 0 for v in vals),
            "median_1s_bps": median(vals) if vals else None}


def render_svg(rows):
    points = {row["date"]: row for row in rows}
    vals = [metric(row) for row in rows]
    low, high = min([0, *vals]), max([0, *vals])
    pad = max(.10 * (high - low), .05)
    low, high = low - pad, high + pad
    y = lambda n: 79 + 215 * (high - n) / (high - low)
    x = lambda i: 90 + 63 * i
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="844" height="386" viewBox="0 0 844 386" role="img">',
             '<title>BTCUSDT maker markout after 1 second, by UTC session</title>',
             '<rect width="844" height="386" fill="white"/>',
             '<g font-family="sans-serif" fill="#202830">',
             '<text x="35" y="32" font-size="21">BTCUSDT | Maker markout at 1 second</text>',
             '<text x="35" y="56" font-size="13">Mean per matched trade, bps before fees and rebates | First UTC day of each month, 2026</text>']
    for v in sorted({0, *(low + (high - low)*i/4 for i in range(1, 4))}):
        if v != 0 and abs(y(v) - y(0)) < 14:
            continue
        lines.append(f'<path d="M66,{y(v):.2f}H807" stroke="{"#8c97a2" if v == 0 else "#e2e8ee"}"/>')
        lines.append(f'<text x="58" y="{y(v)+4:.2f}" text-anchor="end" font-size="11">{v:.2f}</text>')
    for i, day in enumerate(DAYS):
        xx = x(i)
        lines.append(f'<text x="{xx}" y="322" text-anchor="middle" font-size="11">{day[5:]}</text>')
        if day in points:
            row = points[day]
            color = "#995121" if row["cohort"] == "reference" else "#285ac4"
            v = metric(row)
            lines.append(f'<circle cx="{xx}" cy="{y(v):.2f}" r="5" fill="{color}"><title>{escape(day)}: {v:+.4f} bps</title></circle>')
        else:
            lines.append(f'<text x="{xx}" y="340" text-anchor="middle" font-size="10">missing</text>')
    lines += ['<circle cx="40" cy="362" r="5" fill="#285ac4"/><text x="52" y="366" font-size="12">New sessions</text>',
              '<circle cx="165" cy="362" r="5" fill="#995121"/><text x="177" y="366" font-size="12">v0.1 reference</text>',
              '</g></svg>']
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--out-dir", type=Path, default=Path("out/v02"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    inputs, rows = {}, []
    # Reproduce the reference before scoring any new session. Keep final output chronological.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for batch in (m.DAYS, tuple(d for d in DAYS if d not in m.DAYS)):
            futures = {(day, kind): pool.submit(fetch_input, kind, day, args.data_dir, args.download)
                       for day in batch for kind in KINDS}
            for day in batch:
                inputs[day] = {k: futures[day, k].result() for k in KINDS}
                if any(path is None for _, path in inputs[day].values()):
                    if day in m.DAYS:
                        raise ValueError(f"{day}: required v0.1 reference unavailable")
                    print(f"{day}: missing input", flush=True)
                    continue
                row = analyze_day(day, inputs[day])
                if day in m.DAYS:
                    check_baseline(day, inputs[day], row)
                rows.append(row)
                print(f"{day}: {row['counts']['retained']:,} fills, {metric(row):+.4f} bps", flush=True)
    rows.sort(key=lambda row: row["date"])
    manifest = {"market": f"{m.VENUE}/{m.SYMBOL}", "clock": "exchange_timestamp_us",
                "max_quote_age_ms": AGE_MS, "horizons_seconds": list(m.HORIZONS),
                "days": [{"date": d, "cohort": "reference" if d in m.DAYS else "new",
                          **{k: inputs[d][k][0] for k in KINDS}} for d in DAYS]}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (args.out_dir / "summary.json").write_text(
        json.dumps({"new_cohort": summarize(rows), "days": rows}, indent=2) + "\n", encoding="utf-8")
    with (args.out_dir / "daily.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date_utc", "cohort", "quotes", "trades", "retained", "retained_pct",
                         "capture_bps", "markout_1s_bps", "markout_5s_bps", "markout_30s_bps"])
        for row in rows:
            c = row["counts"]
            writer.writerow([row["date"], row["cohort"], row["quotes"], c["trades"], c["retained"],
                             f"{100 * c['retained'] / c['trades']:.6f}", row["means"][0]["capture_bps"],
                             *(metric(row, h) for h in m.HORIZONS)])
    (args.out_dir / "daily.svg").write_text(render_svg(rows), encoding="utf-8")
    print(json.dumps(summarize(rows)), flush=True)


if __name__ == "__main__":
    main()

