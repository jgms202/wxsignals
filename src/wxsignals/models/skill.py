"""Skill metrics by lead day. `python -m wxsignals.models.skill` writes reports/skill.{json,md}.

Only forecasts issued before `heldout_start` are scored here. The held-out period is
scored once, by the backtest (see BACKTEST.md).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config, store
from .train import QCOLS, QS

POINT = ["raw", "bias", "qm", "q50", "persistence", "climatology", "neso"]
LABEL = {"raw": "Before correction", "bias": "+ rolling bias", "qm": "+ quantile map",
         "q50": "Final (quantile GBM median)", "persistence": "Persistence",
         "climatology": "Climatology", "neso": "NESO"}


def pinball(y: np.ndarray, q: np.ndarray, tau: float) -> np.ndarray:
    d = y - q
    return np.maximum(tau * d, (tau - 1) * d)


def crps_from_quantiles(y: np.ndarray, qmat: np.ndarray) -> float:
    """CRPS approximated as twice the mean pinball loss over the quantile levels."""
    return float(2 * np.mean([pinball(y, qmat[:, i], t).mean() for i, t in enumerate(QS)]))


def score(fc: pd.DataFrame) -> dict[str, object]:
    out: dict[str, object] = {}
    for tgt, g in fc.groupby("target"):
        g = g[g["y"].notna()]
        by_lead = []
        for lead, h in g.groupby("lead_day"):
            row: dict[str, object] = {"lead_day": int(lead), "n": int(len(h))}
            y = h["y"].to_numpy(float)
            for c in POINT:
                ok = h[c].notna().to_numpy()
                if ok.sum() < 200:
                    continue
                e = h[c].to_numpy(float)[ok] - y[ok]
                row[f"mae_{c}"] = round(float(np.abs(e).mean()), 1)
                row[f"rmse_{c}"] = round(float(np.sqrt((e ** 2).mean())), 1)
                row[f"n_{c}"] = int(ok.sum())
            # Like-for-like with NESO: our final forecast on the rows NESO covers.
            ok = h["neso"].notna().to_numpy()
            if ok.sum() >= 200:
                row["mae_q50_on_neso_rows"] = round(float(np.abs(
                    h["q50"].to_numpy(float)[ok] - y[ok]).mean()), 1)
            qm = h[QCOLS].to_numpy(float)
            row["crps"] = round(crps_from_quantiles(y, qm), 1)
            row["crps_point_as_dist_mae"] = row.get("mae_q50")
            row["coverage_10_90"] = round(float(((y >= qm[:, 0]) & (y <= qm[:, -1])).mean()), 3)
            # PIT histogram on the 6 bins the 5 quantiles define (expected .10 .15 .25 .25 .15 .10)
            b = (y[:, None] > qm).sum(axis=1)
            row["pit_bins"] = [round(float((b == i).mean()), 3) for i in range(len(QS) + 1)]
            by_lead.append(row)
        out[str(tgt)] = by_lead
    return out


def to_markdown(s: dict[str, object], period: str) -> str:
    lines = [f"# Skill report\n\nForecasts issued {period}. Walk-forward, monthly refit. "
             "MAE in MW by lead day (lead day 1 = 0 to 24 h after a 00:00 UTC issue).\n"]
    for tgt, rows in s.items():
        lines.append(f"\n## {tgt}\n")
        cols = [c for c in POINT if any(f"mae_{c}" in r for r in rows)]  # type: ignore[union-attr,attr-defined]
        lines.append("| Lead | " + " | ".join(LABEL[c] for c in cols)
                     + " | Final on NESO rows | CRPS | 10-90% coverage |")
        lines.append("|---|" + "---|" * (len(cols) + 3))
        for r in rows:  # type: ignore[union-attr,attr-defined]
            lines.append(f"| {r['lead_day']} | " + " | ".join(
                str(r.get(f"mae_{c}", "")) for c in cols)
                + f" | {r.get('mae_q50_on_neso_rows', '')} | {r['crps']} "
                  f"| {r['coverage_10_90']} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    import sys

    cfg = config.load()
    held = pd.Timestamp(cfg["heldout_start"], tz="UTC")
    heldout = "--heldout" in sys.argv  # only after the one-time held-out backtest
    rep = Path(config.ROOT / "reports")
    rep.mkdir(exist_ok=True)
    if heldout and not (rep / "heldout.json").exists():
        raise SystemExit("Run the held-out backtest first (it records the one-time run).")
    fc = store.read_table("forecasts")
    fc = fc[fc["issue_time"] >= held] if heldout else fc[fc["issue_time"] < held]
    s = score(fc)
    period = f"{fc['issue_time'].min():%Y-%m-%d} to {fc['issue_time'].max():%Y-%m-%d}"
    name = "skill_heldout" if heldout else "skill"
    (rep / f"{name}.json").write_text(json.dumps({"period": period, "skill": s}, indent=1))
    (rep / f"{name}.md").write_text(to_markdown(s, period))
    print(to_markdown(s, period))


if __name__ == "__main__":
    main()
