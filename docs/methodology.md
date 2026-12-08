# Methodology

## Measurement

For trade $i$, let $P_i$ be its fill price, $M_i^-$ the pre-fill midpoint, and $M_{i,h}$ the midpoint at horizon $h$. The maker sign $s_i$ is $+1$ for a maker buy and $-1$ for a maker sell. The source reports the **taker** side, so invert it.

$$
\underbrace{10^4 s_i \frac{M_{i,h}-P_i}{M_i^-}}_{\text{maker markout}}
=
\underbrace{10^4 s_i \frac{M_i^- - P_i}{M_i^-}}_{\text{at-fill price advantage}}
+
\underbrace{10^4 s_i \frac{M_{i,h}-M_i^-}{M_i^-}}_{\text{signed mid move}}.
$$

All quantities here are in basis points. The at-fill term is measured relative to a matched midpoint, not the quoted half-spread or realized P&L. Means weight each observed trade row equally; fees and rebates are excluded.

## Alignment and sample

- Binance USD(S)-M BTCUSDT perpetual, Tardis trade and reconstructed best bid/ask CSV samples for October 1 and November 1, 2026 UTC. October was used to develop the pipeline; November uses the same baseline settings. Files are daily provider snapshots based on capture time, so exchange timestamps may straddle a day boundary.
- Use the exchange timestamp on both streams in the baseline. Select the most recent quote **strictly before** the fill and each horizon (1, 5 and 30 s). Never join an equal-timestamp quote at a target. If several quotes share an earlier timestamp, the last source row wins.
- Require all four quote matches to be valid and at most 500 ms old. Reject locked, crossed or incomplete quotes, rather than forwarding a previous valid price through them. Do not extrapolate beyond recorded quote coverage. The baseline uses the same eligible trades at every horizon.
- The sensitivity analysis crosses exchange and capture-server arrival timestamps with a maximum age of 500 ms and 100 ms. Its second table uses only the identical trade rows eligible in all four cases, separating the clock choice from changes in sample composition. The arrival-time result is a sensitivity check, not a reconstruction of what a trader saw: a quote received before a trade message can reflect an exchange event at or after execution.

At one second, the mean markout is between **-0.54 and -0.47 bps** across the two dates and four configurations. Tightening the age cap reduces coverage considerably, particularly in November. On identical matched trades, the clock choice changes the mean markout by less than **0.002 bps** at every reported horizon. These are descriptive estimates for two sessions, not evidence about strategy returns, queue position, fill probability, or other market regimes.

Run `python sensitivity.py --download` to regenerate the statistics in the tables. The command checks all four input fingerprints and reproduces the exchange-time 500 ms reference before writing the sensitivity results.

## All eligible trades per configuration

| Date | Timestamp | Max age (ms) | Coverage of all observed trades | Capture | Net 1s | Net 5s | Net 30s |
|---|---|---:|---:|---:|---:|---:|---:|
| 2026-10-01 | Exchange | 500 | 99.7275% | 0.2893 | -0.5209 | -0.6094 | -0.6797 |
| 2026-10-01 | Exchange | 100 | 80.8237% | 0.3012 | -0.5394 | -0.6265 | -0.7077 |
| 2026-10-01 | Arrival | 500 | 99.7145% | 0.2653 | -0.5200 | -0.6102 | -0.6801 |
| 2026-10-01 | Arrival | 100 | 80.9350% | 0.2757 | -0.5380 | -0.6257 | -0.6999 |
| 2026-11-01 | Exchange | 500 | 99.3746% | 0.3208 | -0.4689 | -0.5759 | -0.7271 |
| 2026-11-01 | Exchange | 100 | 64.3669% | 0.3820 | -0.4974 | -0.6003 | -0.7807 |
| 2026-11-01 | Arrival | 500 | 99.3749% | 0.3152 | -0.4688 | -0.5759 | -0.7265 |
| 2026-11-01 | Arrival | 100 | 64.6008% | 0.3850 | -0.5062 | -0.6184 | -0.7874 |

## Identical trades across all four configurations

| Date | Timestamp | Max age (ms) | Coverage of all observed trades | Capture | Net 1s | Net 5s | Net 30s |
|---|---|---:|---:|---:|---:|---:|---:|
| 2026-10-01 | Exchange | 500 | 79.9808% | 0.3003 | -0.5398 | -0.6263 | -0.7028 |
| 2026-10-01 | Exchange | 100 | 79.9808% | 0.3003 | -0.5398 | -0.6263 | -0.7028 |
| 2026-10-01 | Arrival | 500 | 79.9808% | 0.2749 | -0.5392 | -0.6271 | -0.7024 |
| 2026-10-01 | Arrival | 100 | 79.9808% | 0.2749 | -0.5392 | -0.6271 | -0.7024 |
| 2026-11-01 | Exchange | 500 | 63.4400% | 0.3764 | -0.5010 | -0.6056 | -0.7859 |
| 2026-11-01 | Exchange | 100 | 63.4400% | 0.3764 | -0.5010 | -0.6056 | -0.7859 |
| 2026-11-01 | Arrival | 500 | 63.4400% | 0.3696 | -0.5009 | -0.6057 | -0.7848 |
| 2026-11-01 | Arrival | 100 | 63.4400% | 0.3696 | -0.5009 | -0.6057 | -0.7848 |
