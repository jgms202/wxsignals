"""Write BACKTEST.md from reports/*.json:  python -m wxsignals.backtest.report"""
from __future__ import annotations

import json
from typing import Any

from .. import config

NAME = {"surprise": "Surprise vs NESO", "surprise_wind": "Wind surprise", "revision": "Revision",
        "tightness": "Tightness"}

HEAD = """# Backtest

Reproduce: `make backfill && make train && make backtest` (development period).
The held-out period was run once with `python -m wxsignals.backtest.walkforward --heldout`;
the code refuses to run it again while `reports/heldout.json` exists.

**Research only. Not investment advice. No real orders.**

## Rules

- **Point in time.** Every input has an `available_at`; every forecast an `issue_time`. Rows
  are built by `pit.join_available` and checked by `pit.assert_point_in_time`
  (`tests/test_no_lookahead.py`).
- **Issue time.** A forecast for delivery day D at lead day L is issued at 00:00 UTC on day
  D - (L - 1), using the ECMWF IFS forecast as it stood 24 x L hours before each half hour
  (Open-Meteo previous-runs archive). Lead day 1 is 0 to 24 h after issue.
- **Walk-forward.** Models are refit each month on data published before that month. The final
  calibration stage is trained only on earlier out-of-sample forecasts. No K-fold.
- **Market target.** System (imbalance) price minus Market Index (MID, APX) price for the same
  half hour. Statistics by lead use daily means, so the sample size is days.
- **Paper strategy.** Position = clip(signal / {scale:.0f} MW, -1, 1) x {limit} MW in that
  spread, set at issue time, lead day 1. Cost {cost} GBP/MWh. Nothing is fitted to prices.
  Tightness uses (percentile - 0.5) x 2 as the signal.
- **Zero-skill baseline.** {n} shuffles of whole days of the signal against days of the spread.
  `p` is the share of shuffles with at least the strategy's P&L.
- **Caveat.** MID is an index of trades near delivery, not a price dealable at issue time. This
  tests information, not an executable strategy.

## What was changed during development (before the held-out run)

1. The final quantile stage first used deep trees with date-like features. It memorised
   outcomes (train MAE 1,100 MW, test 1,800 MW for wind) and its 10-90% band covered about
   50%. Replaced by small trees on the error left after bias correction.
2. The raw gap to NESO had a standing offset: NESO's wind forecast ran about 1.5 GW above
   metered wind outturn. The surprise signals now subtract the trailing 30-day mean gap
   (earlier issue times only). Model version 0.2.0.

No change was made after the held-out run.
"""


def _table(res: dict[str, Any]) -> str:
    out = ["| Signal | P&L (GBP) | Gross (GBP) | Sharpe | Max drawdown | Day hit rate | Turnover "
           "| Zero-skill 95% | p | Daily r, lead 1 | Hit rate, lead 1 (95% CI) |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, r in res["signals"].items():
        s = r["strategy"]
        a = next((x for x in r["by_lead"] if x["lead_day"] == 1), None)
        r1 = f"{a['pearson']:+.3f}" if a else ""
        h1 = f"{a['hit_rate']:.3f} ({a['hit_lo']:.2f}-{a['hit_hi']:.2f})" if a else ""
        out.append(f"| {NAME[k]} | {s['total_gbp']:,.0f} | {s['gross_gbp']:,.0f} | "
                   f"{s['sharpe']:.2f} | {s['max_drawdown_gbp']:,.0f} | {s['day_hit_rate']:.3f} | "
                   f"{s['turnover']:.3f} | {s['shuffle_total_p95']:,.0f} | "
                   f"{s['shuffle_p_value']:.3f} | {r1} | {h1} |")
    return "\n".join(out)


def _splits(res: dict[str, Any]) -> str:
    out = []
    for k, r in res["signals"].items():
        parts = []
        for grp in ("season", "year", "wind_regime"):
            parts.append("; ".join(f"{name} {st.get('total_gbp', 0):,.0f}"
                                   for name, st in r["splits"][grp].items()))
        out.append(f"- **{NAME[k]}** (P&L, GBP). Season: {parts[0]}. Year: {parts[1]}. "
                   f"Wind regime: {parts[2]}.")
    return "\n".join(out)


def main() -> None:
    rep = config.ROOT / "reports"
    dev = json.loads((rep / "backtest.json").read_text())
    c = dev["config"]
    md = HEAD.format(scale=c["signal_scale_mw"], limit=c["position_limit_mw"],
                     cost=c["cost_gbp_per_mwh"], n=c["n_shuffles"])
    p = dev["period"]
    md += (f"\n## Development period: {p['from']} to {p['to']} ({p['days']} days)\n\n"
           + _table(dev) + "\n\n### Where it works and where it fails\n\n" + _splits(dev) + "\n")
    h = rep / "heldout.json"
    if h.exists():
        held = json.loads(h.read_text())
        p, fr = held["period"], held["first_run"]
        md += (f"\n## Held-out period: {p['from']} to {p['to']} ({p['days']} days)\n\n"
               f"**First and only run: {fr['utc']}, git commit `{fr['git_sha']}`.**\n\n"
               + _table(held) + "\n\n" + _splits(held) + "\n")
    else:
        md += "\n## Held-out period\n\nNot evaluated yet.\n"
    f = rep / "findings.md"
    if f.exists():
        md += "\n" + f.read_text()
    (config.ROOT / "BACKTEST.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
