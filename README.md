# Perp maker markouts

How much of the price advantage on observed BTCUSDT maker fills survives the next 1, 5 and 30 seconds?

![BTCUSDT maker markouts on October 1 and November 1, 2026](results/markouts.svg)

On both days, the mean at-fill price advantage was positive, but the subsequent mid-price move more than offset it at all three horizons, before fees and rebates. At 1 second the mean markout ranged from **−0.54 to −0.47 bps** across the tested clock and quote-age choices. This describes two sessions, not a trading strategy or a prediction of maker profitability.

## v0.2: 2026 first-of-month replication

The one-second mean markout was negative in **all 10 added BTCUSDT sessions**,
before fees and rebates. The median of the new session means was **−0.584 bps**.
October and November are the original reference sessions.
[Daily chart](results/replication-2026/daily.svg) ·
[Daily results](results/replication-2026/daily.csv) ·
[Method and reproduction](docs/replication-2026.md)

## Reproduce

Python 3.11+; no third-party packages.

```sh
python -m unittest -v
python markouts.py --download
python sensitivity.py
```

Unit tests run offline on synthetic fixtures. The empirical runs use trades and best bid/ask for Binance USD(S)-M BTCUSDT perpetual on October 1 and November 1, 2026 UTC. The [Tardis sample files](https://docs.tardis.dev/downloadable-csv-files/overview) are about 75 MB total, need no API key, and are not redistributed here. The scripts verify cached and downloaded files against the URLs, sizes and SHA-256 checksums in [inputs.json](inputs.json). With matching files already in `data/`, omit `--download` to run fully offline. If the source stops serving the files, only users who have the exact inputs can reproduce the empirical results; the code, synthetic tests and published findings still work offline.

Outputs go to `out/`. See the [methodology and sensitivity tables](docs/methodology.md) for formulas, matching rules, coverage, and caveats. The checked-in figure and reference summaries contain session-level statistics only; an observation horizon is not a time series sampling interval.

[MIT license](LICENSE) covers the project code and original documentation. Tardis data remain subject to the [supplier's terms](https://docs.tardis.dev/legal/terms-of-service).
