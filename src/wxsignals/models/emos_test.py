"""EMOS test on the real ECMWF ensemble sample (wind, 12 UTC, `ens_wind` table).

Question: does a true ensemble, calibrated with EMOS, give a better probabilistic
wind forecast than our statistical quantiles from the deterministic run?

Point in time:
- The power curve is fitted on best-estimate weather and outturn before the first run.
- A 00Z run is counted as available 24 h later, the issue time of our lead-day rows:
  step 36 h = lead day 1, 84 = 3, 132 = 5, 180 = 7. That is fair to our forecast,
  and a little unfair to the ensemble (it is 16 h older than it needs to be).
- EMOS is refitted for each valid day on earlier valid days whose outturn was known
  at the issue time. The first `MIN_TRAIN` days are training only.

    python -m wxsignals.models.emos_test      # writes reports/emos.json and .md
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config, store
from .postprocess import emos_fit, emos_quantiles
from .skill import QS, crps_from_quantiles
from .wind import FleetPowerCurve

LEAD_OF_STEP = {36: 1, 84: 3, 132: 5, 180: 7}
MIN_TRAIN = 20
QCOLS = [f"q{int(q * 100)}" for q in QS]


def member_power() -> pd.DataFrame:
    ens = store.read_table("ens_wind")
    first = ens["run_time"].min()
    nwp = store.read_table("nwp_features", "lead_day = 0")[["valid_time", "ws100_off", "ws100_on"]]
    out = store.read_table("wind_outturn")[["valid_time", "wind_mw"]]
    tr = nwp.merge(out, on="valid_time").dropna()
    tr = tr[(tr["valid_time"] < first) & (tr["valid_time"] >= first - pd.Timedelta(days=365))]
    pc = FleetPowerCurve().fit(tr["ws100_off"], tr["ws100_on"], tr["wind_mw"])
    ens["mw"] = pc.predict(ens["ws100_off"], ens["ws100_on"])
    # Outturn for the hour from valid_time (two half hours).
    hourly = out.assign(valid_time=out["valid_time"].dt.floor("h")).groupby(
        "valid_time", as_index=False)["wind_mw"].mean()
    g = ens.groupby(["run_time", "step_h", "valid_time"])["mw"]
    d = g.agg(mean="mean", spread="std").reset_index()
    for q, c in zip(QS, QCOLS, strict=True):
        d["ens_" + c] = g.quantile(q).to_numpy()
    d = d.merge(hourly.rename(columns={"wind_mw": "y"}), on="valid_time").dropna(subset=["y"])
    d["lead_day"] = d["step_h"].map(LEAD_OF_STEP)
    d["issue_time"] = d["run_time"] + pd.Timedelta(hours=24)
    return d


def add_emos(d: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for _, g in d.groupby("lead_day"):
        g = g.sort_values("valid_time").reset_index(drop=True)
        q = np.full((len(g), len(QS)), np.nan)
        for i in range(len(g)):
            # Outturn is published within the hour: usable if valid before this issue time.
            tr = g[g["valid_time"] + pd.Timedelta(hours=1) <= g.loc[i, "issue_time"]]
            if len(tr) < MIN_TRAIN:
                continue
            p = emos_fit(tr["mean"].to_numpy(), tr["spread"].to_numpy(), tr["y"].to_numpy())
            q[i] = emos_quantiles(p, g.loc[[i], "mean"].to_numpy(),
                                  g.loc[[i], "spread"].to_numpy(), list(QS))[0]
        for j, c in enumerate(QCOLS):
            g["emos_" + c] = np.clip(q[:, j], 0, None)
        parts.append(g)
    return pd.concat(parts, ignore_index=True)


def add_ours(d: pd.DataFrame) -> pd.DataFrame:
    f = store.read_table("forecasts", "target = 'wind'")
    f = f[["valid_time", "lead_day", *QCOLS]]
    # Mean of the two half hours of the hour, per lead.
    f = f.assign(valid_time=f["valid_time"].dt.floor("h")).groupby(
        ["valid_time", "lead_day"], as_index=False)[QCOLS].mean()
    return d.merge(f.rename(columns={c: "ours_" + c for c in QCOLS}),
                   on=["valid_time", "lead_day"], how="left")


def score(d: pd.DataFrame) -> dict[str, object]:
    ok = d.dropna(subset=["emos_q50", "ours_q50"])
    rows = []
    for lead, g in ok.groupby("lead_day"):
        y = g["y"].to_numpy()
        r: dict[str, object] = {"lead_day": int(lead), "n": int(len(g))}
        for name in ("ens", "emos", "ours"):
            q = g[[f"{name}_{c}" for c in QCOLS]].to_numpy()
            r[f"crps_{name}"] = float(crps_from_quantiles(y, q))
            r[f"mae_{name}"] = float(np.mean(np.abs(y - g[f"{name}_q50"])))
            r[f"cover_{name}"] = float(np.mean((y >= g[f"{name}_q10"]) & (y <= g[f"{name}_q90"])))
        rows.append(r)
    return {
        "first_run": str(d["run_time"].min()), "last_run": str(d["run_time"].max()),
        "runs": int(d["run_time"].nunique()), "min_train_days": MIN_TRAIN,
        "members": 50, "valid_hour_utc": 12, "by_lead": rows,
    }


def to_markdown(r: dict[str, object]) -> str:
    lines = [
        "# EMOS test on a real ECMWF ensemble sample (wind, 12 UTC)", "",
        f"Runs {r['first_run'][:10]} to {r['last_run'][:10]} ({r['runs']} runs, 50 members). "  # type: ignore[index]
        f"EMOS trains on at least {r['min_train_days']} earlier days. CRPS and MAE in MW.", "",
        "| Lead day | n | CRPS raw ens | CRPS EMOS | CRPS ours | MAE EMOS | MAE ours "
        "| 10-90% cover raw | EMOS | ours |", "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for x in r["by_lead"]:  # type: ignore[attr-defined]
        lines.append(
            f"| {x['lead_day']} | {x['n']} | {x['crps_ens']:.0f} | {x['crps_emos']:.0f} "
            f"| {x['crps_ours']:.0f} | {x['mae_emos']:.0f} | {x['mae_ours']:.0f} "
            f"| {x['cover_ens']:.2f} | {x['cover_emos']:.2f} | {x['cover_ours']:.2f} |")
    lines += ["", "Small sample: one hour per day. Read it as an indication, not a result."]
    return "\n".join(lines) + "\n"


def main() -> None:
    d = add_ours(add_emos(member_power()))
    r = score(d)
    out = Path(config.ROOT) / "reports"
    (out / "emos.json").write_text(json.dumps(r, indent=1) + "\n")
    (out / "emos.md").write_text(to_markdown(r))
    print(to_markdown(r))


if __name__ == "__main__":
    main()
