"""Observed maker markouts; no external Python dependencies."""
import argparse
from array import array
from bisect import bisect_left
from collections import Counter
import csv
from datetime import date
import gzip
import hashlib
import json
from math import isfinite, nan
from pathlib import Path
from urllib.request import urlopen
import shutil

VENUE = "binance-futures"
SYMBOL = "BTCUSDT"
DAYS = ("2026-10-01", "2026-11-01")
HORIZONS = (1, 5, 30)
US = 1_000_000


def rows(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if (row["exchange"], row["symbol"]) != (VENUE, SYMBOL):
                raise ValueError(f"Unexpected instrument in {path}")
            yield row


def quote_mid(bid, ask):
    try:
        b, a = float(bid), float(ask)
    except (TypeError, ValueError):
        return nan
    return (b + a) / 2 if 0 < b < a and isfinite(a) else nan


class Quotes:
    def __init__(self, ticks):
        self.times = array("q")
        self.mids = array("d")
        for t, m in ticks:
            self.times.append(t)
            self.mids.append(m)
        if not self.times:
            raise ValueError("No quotes")
        if any(self.times[i-1] > self.times[i] for i in range(1, len(self.times))):
            # Stable chronological ordering; CSV order breaks historic quote ties.
            order = sorted(range(len(self.times)), key=self.times.__getitem__)
            self.times = array("q", (self.times[i] for i in order))
            self.mids = array("d", (self.mids[i] for i in order))

    def mid_before(self, target, tolerance):
        if target > self.times[-1]:
            return None, "outside_quote_window"
        i = bisect_left(self.times, target) - 1
        if i < 0:
            return None, "outside_quote_window"
        if target - self.times[i] > tolerance:
            return None, "stale_quote"
        m = self.mids[i]
        return (m, None) if isfinite(m) else (None, "invalid_quote")


def components(taker, fill, pre, post):
    sign = {"sell": 1, "buy": -1}[taker]
    scale = sign * 10_000 / pre
    return ((pre - fill) * scale, (post - pre) * scale, (post - fill) * scale)


def sample(quotes, trades, tolerance):
    totals = [[0.0] * 3 for _ in HORIZONS]
    counts = Counter()
    for tr in trades:
        counts["trades"] += 1
        try:
            t, p = int(tr["timestamp"]), float(tr["price"])
        except (TypeError, ValueError):
            counts["invalid_trade"] += 1
            continue
        if tr["side"] not in ("buy", "sell") or not isfinite(p) or p <= 0:
            counts["invalid_trade"] += 1
            continue
        pre, why = quotes.mid_before(t, tolerance)
        if why:
            counts["pre_" + why] += 1
            continue
        samples = []
        for h in HORIZONS:
            mid, why = quotes.mid_before(t + h * US, tolerance)
            if why:
                counts[f"post_{h}s_{why}"] += 1
                break
            samples.append(components(tr["side"], p, pre, mid))
        else:
            counts["retained"] += 1
            for total, values in zip(totals, samples):
                for i, v in enumerate(values):
                    total[i] += v
    n = counts["retained"]
    if not n:
        raise ValueError(f"No matched fills: {dict(counts)}")
    output = [{"seconds": h, **dict(zip(("capture_bps", "mid_move_bps", "markout_bps"),
                                      (v / n for v in total)))}
              for h, total in zip(HORIZONS, totals)]
    return dict(counts), output


def sample_url(kind, day):
    d = date.fromisoformat(day)
    return f"https://datasets.tardis.dev/v1/{VENUE}/{kind}/{d:%Y/%m/%d}/{SYMBOL}.csv.gz"


def fingerprint(path, url):
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"url": url, "sha256": digest, "bytes": path.stat().st_size}


def source(kind, day, folder, fetch, expected):
    url = sample_url(kind, day)
    path = folder / f"{VENUE}_{kind}_{day}_{SYMBOL}.csv.gz"

    def verify(candidate):
        if fingerprint(candidate, url) != expected:
            raise ValueError(f"{path}: input does not match the manifest (URL, bytes or SHA-256)")

    if path.exists():
        verify(path)
    else:
        if not fetch:
            raise FileNotFoundError(f"{path}: run with --download or supply the original file")
        folder.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        try:
            with urlopen(url, timeout=90) as response, tmp.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            verify(tmp)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    return path, expected


def render_svg(days):
    # One panel per session, a common y-axis and the same fills at all horizons.
    fields = ("capture_bps", "mid_move_bps", "markout_bps")
    names = ("At-fill capture", "Signed mid move", "Net markout")
    colors = ("#007e87", "#b94c22", "#334bb0")
    top, height = 99, 220
    ys = [row[f] for day in days for row in day["means"] for f in fields]
    lo, hi = min(0, *ys), max(0, *ys)
    padding = max((hi - lo) * .12, .00001)
    lo, hi = lo - padding, hi + padding

    def y(v):
        return top + height * (hi-v)/(hi-lo)

    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="800" height="424" viewBox="0 0 800 424" role="img">',
             '<title>BTCUSDT observed maker markouts (basis points)</title>',
             '<rect width="800" height="424" fill="#ffffff"/>',
             '<g font-family="sans-serif" fill="#202830">',
             '<text x="30" y="34" font-size="21">BTCUSDT | Observed maker markouts</text>',
             '<text x="30" y="57" font-size="13">Mean bps per matched trade, before fees | Shared y-axis</text>']
    width = 660 / len(days)
    for i, day in enumerate(days):
        x0 = 85 + width * i
        lines.append(f'<text x="{x0}" y="84" font-size="13">{day["date"]} UTC | n={day["counts"]["retained"]:,}</text>')
        for v in sorted({lo+(hi-lo)*k/4 for k in range(5)} | {0}):
            yy = y(v)
            color = "#7a8694" if v == 0 else "#e2e8ee"
            lines.append(f'<path d="M{x0},{yy:.2f} h{width-28}" stroke="{color}"/>')
            if i == 0 and (v == 0 or abs(yy-y(0)) > 13):
                lines.append(f'<text x="76" y="{yy+4:.2f}" text-anchor="end" font-size="10">{v:.3g}</text>')
        xs = [x0 + (j+.5)*(width-28)/len(HORIZONS) for j in range(len(HORIZONS))]
        for x, h in zip(xs, HORIZONS):
            lines.append(f'<text x="{x:.2f}" y="340" text-anchor="middle" font-size="12">{h}s</text>')
        for f, color in zip(fields, colors):
            points = [(x,y(row[f])) for x,row in zip(xs, day["means"])]
            pts = " ".join(f"{x:.2f},{yy:.2f}" for x,yy in points)
            lines.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/>')
            lines += [f'<circle cx="{x:.2f}" cy="{yy:.2f}" r="4" fill="{color}"/>' for x,yy in points]
    for i, (name, color) in enumerate(zip(names, colors)):
        x = 89 + i*200
        lines.append(f'<circle cx="{x}" cy="381" r="4" fill="{color}"/><text x="{x+11}" y="385" font-size="13">{name}</text>')
    return "\n".join(lines + ["</g></svg>", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--out-dir", type=Path, default=Path("out"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--manifest", type=Path, default=Path("inputs.json"))
    parser.add_argument("--quote-age-ms", type=int, default=500)
    args = parser.parse_args()
    if args.quote_age_ms < 1:
        parser.error("--quote-age-ms must be positive")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    days = []
    for day in DAYS:
        quote_file, qm = source("quotes", day, args.data_dir, args.download, manifest[day]["quotes"])
        trade_file, tm = source("trades", day, args.data_dir, args.download, manifest[day]["trades"])
        quotes = Quotes((int(r["timestamp"]), quote_mid(r["bid_price"], r["ask_price"]))
                        for r in rows(quote_file))
        counts, means = sample(quotes, rows(trade_file), args.quote_age_ms * 1000)
        days.append({"date": day, "quotes": len(quotes.times), "counts": counts, "means": means,
                     "inputs": {"quotes": qm, "trades": tm}})
    result = {"market": f"{VENUE}/{SYMBOL}", "clock": "exchange_timestamp_us",
              "quote_age_ms": args.quote_age_ms, "days": days}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (args.out_dir / "markouts.svg").write_text(render_svg(days), encoding="utf-8")
    for day in days:
        print(day["date"], day["counts"], [round(x["markout_bps"], 4) for x in day["means"]])


if __name__ == "__main__":
    main()
