# BTCUSDT maker markouts: 2026 first-of-month replication

This is a fixed-calendar replication of the two-session v0.1 case study. The
instrument, venue, forward horizons (1, 5 and 30 seconds), exchange timestamps,
strict backward quote joins and 500 ms maximum quote age are unchanged.

Run with Python 3.11+ from the repository root:

```sh
python -m unittest -v
python replicate_2026.py --download
```

Omit `--download` to rerun from cached files when all inputs are available.
Both cached and downloaded inputs are verified against the committed manifest before analysis.
The script checks the October and November inputs, matched-fill counts and
all markout means against the v0.1 results before analyzing the added sessions.
Data come from Tardis; no raw trades or quotes are committed.

The 12 candidate dates are the first UTC day of each month in 2026. October
and November are previously seen reference sessions and are not included in
the new-session headline statistics. All 24 inputs were available. If a pinned input becomes unavailable or fails verification, the run stops rather than silently reducing the sample.

The daily chart shows each session's mean 1-second markout with equal visual
weight. The summary uses a median across days and counts negative days; it
does not pool fills across dates. Coverage and longer horizons are in the CSV.
These are observed fills, before fees and rebates, selected on a fixed
first-of-month calendar. They are not a representative random sample of all
2026 days and do not estimate strategy P&L or fill probability.

- [Daily chart](../results/replication-2026/daily.svg)
- [Daily metrics and coverage](../results/replication-2026/daily.csv)
- [Input fingerprints and any missing pairs](../results/replication-2026/manifest.json)
- [Detailed counts and means](../results/replication-2026/summary.json)

## Result

The mean 1-second markout was negative in 10 of 10 new sessions. The median of the new session means was -0.5844 bps. October and November are excluded from both figures.
