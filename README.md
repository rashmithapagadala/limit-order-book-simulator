# Limit Order Book Queue & Adverse-Selection Simulator

An event-driven limit order book and a controlled **synthetic** order-flow
laboratory for studying passive quoting: queue position, fill rate, quote
latency, volatility regimes, and post-fill markouts.

> Draft for review. The order flow is simulated, not real market data, and
> the results demonstrate mechanisms in this simulator only — they are not
> evidence of a profitable strategy on any real venue.

## What is implemented

- `src/order_book.py` — price-time priority matching engine using integer
  tick prices: limit and market orders, partial fills, cancels, FIFO queues
  at each price level, queue-ahead lookup, and execution at the resting
  order's price.
- `src/simulator.py` — synthetic external order flow plus a passive quoting
  strategy that posts 10 units one tick either side of the mid and refreshes
  every 40 steps. Quote refreshes can be delayed by 0, 5, or 20 steps to
  model latency; during the delay the old quotes stay live and can go stale.
- Volatility alternates in 5,000-step low/high regimes. External market-order
  direction is correlated with a latent mid-price innovation that moves the
  mid immediately after trading, which creates adverse selection against
  stale passive quotes.
- Every strategy fill is marked out 100 steps later:
  buy markout = future mid − fill price; sell markout = fill price − future
  mid. Markouts are quantity-weighted and reported in basis points.

## Results from the saved run

Five seeds, 30,000 steps per run, per latency scenario. Full numbers are in
`results/summary.json`; per-fill data is in `results/fills.csv`.

| Quote latency | Fill rate | Avg queue ahead | 100-step markout | Adverse fills (qty-wtd) | Fills |
|---:|---:|---:|---:|---:|---:|
| 0 steps | 26.1% | 197.8 | +0.368 bp | 35.1% | 3,084 |
| 5 steps | 25.9% | 205.7 | +0.307 bp | 37.3% | 3,078 |
| 20 steps | 28.9% | 192.7 | +0.218 bp | 39.9% | 3,402 |

Markout by regime (100-step, quantity-weighted):

| Quote latency | Low volatility | High volatility |
|---:|---:|---:|
| 0 steps | +0.508 bp | +0.325 bp |
| 5 steps | +0.482 bp | +0.258 bp |
| 20 steps | +0.440 bp | +0.145 bp |

Interpretation inside this simulator: slower quote refresh did not reduce
fills — the 20-step scenario filled slightly *more* — but the fills were
worse. Markout fell from +0.368 bp to +0.218 bp as latency rose from 0 to 20
steps, the adverse-fill share rose from 35.1% to 39.9%, and the deterioration
was largest in the high-volatility regime. That is the classic passive-quoting
trade-off: stale quotes get filled precisely when the market is moving
against them. Mean marked-to-mid PnL per run was noisy across scenarios
($11.70, $6.50, and $11.73 at 0/5/20-step latency) because it includes
unhedged ending inventory, so markout — not PnL — is the cleaner metric here.

Run `python run.py` to regenerate `results/latency_markout.png`.

## Run it

```bash
pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 run.py
```

`run.py` regenerates `results/summary.json`, `results/fills.csv`,
`results/scenario_summaries.csv`, and `results/latency_markout.png`.

## Limitations

- Synthetic flow with hand-chosen parameters; no calibration to a real
  instrument, venue, fees/rebates, tick-size regime, or auction/halting rules.
- One instrument, no inventory limits or hedging, no queue-position decay
  from cancels ahead of the strategy beyond the shared FIFO book, and no
  partial-fill signalling or hidden/iceberg orders.
- Latency is modeled only as delayed quote refresh, not as delayed market
  data, order-entry jitter, or cancel/replace races at a real exchange.
- External participants follow fixed rules and do not learn or react
  strategically to the quoting strategy.
- Results are seed- and parameter-dependent; treat the direction of the
  latency/regime effects as a hypothesis to test on real data, not a finding.
