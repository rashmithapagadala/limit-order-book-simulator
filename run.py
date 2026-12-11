"""Run latency scenarios and save summary + charts. Synthetic data only."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from src.simulator import run_experiment

ROOT = Path(__file__).parent


def weighted_markout(df):
    return float(np.average(df["markout_bps"], weights=df["qty"])) if len(df) else 0.0


def main():
    summaries, fills = run_experiment(seeds=range(5), latencies=(0, 5, 20))
    (ROOT / "results").mkdir(exist_ok=True)
    summaries.to_csv(ROOT / "results" / "scenario_summaries.csv", index=False)
    fills.to_csv(ROOT / "results" / "fills.csv", index=False)

    by_latency = {}
    for latency, group in summaries.groupby("latency"):
        f = fills[fills["latency"] == latency]
        by_latency[str(int(latency))] = {
            "mean_fill_rate": float(group["fill_rate"].mean()),
            "mean_pnl": float(group["pnl"].mean()),
            "mean_avg_queue_ahead": float(group["avg_queue_ahead"].mean()),
            "total_filled_qty": int(f["qty"].sum()),
            "n_fills": int(len(f)),
            "qty_weighted_markout_bps_100step": weighted_markout(f),
            "adverse_fill_share_qty_weighted": float(
                f.loc[f["markout_bps"] < 0, "qty"].sum() / f["qty"].sum()) if len(f) else 0.0,
        }
    by_regime = {}
    for (latency, regime), f in fills.groupby(["latency", "regime"]):
        by_regime[f"latency_{int(latency)}_{regime}"] = {
            "qty_weighted_markout_bps_100step": weighted_markout(f),
            "filled_qty": int(f["qty"].sum()),
            "n_fills": int(len(f)),
        }
    summary = {
        "data": "synthetic order flow (not real market data)",
        "seeds": list(range(5)), "steps_per_run": 30_000,
        "refresh_every_steps": 40, "quote_size": 10, "quote_offset_ticks": 1,
        "markout_horizon_steps": 100,
        "by_latency_steps": by_latency, "by_latency_and_regime": by_regime,
    }
    (ROOT / "results" / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))

    lat = [0, 5, 20]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    axes[0].bar([str(x) for x in lat], [by_latency[str(x)]["qty_weighted_markout_bps_100step"] for x in lat], color="firebrick")
    axes[0].axhline(0, color="black", linewidth=0.8)
    axes[0].set(title="100-step markout by latency", xlabel="Latency (steps)", ylabel="bps (qty-weighted)")
    axes[1].bar([str(x) for x in lat], [by_latency[str(x)]["mean_fill_rate"] * 100 for x in lat], color="steelblue")
    axes[1].set(title="Fill rate by latency", xlabel="Latency (steps)", ylabel="% of quoted qty")
    regimes = ["low_vol", "high_vol"]
    x = np.arange(len(lat)); width = 0.35
    for i, regime in enumerate(regimes):
        vals = [by_regime[f"latency_{l}_{regime}"]["qty_weighted_markout_bps_100step"] for l in lat]
        axes[2].bar(x + (i - 0.5) * width, vals, width=width, label=regime)
    axes[2].axhline(0, color="black", linewidth=0.8)
    axes[2].set_xticks(x, [str(l) for l in lat])
    axes[2].set(title="Markout by regime", xlabel="Latency (steps)", ylabel="bps")
    axes[2].legend()
    fig.tight_layout()
    fig.savefig(ROOT / "results" / "latency_markout.png", dpi=160)


if __name__ == "__main__":
    main()
