"""Interim-review diagnostic: did the factor environment change between the A-3 discovery
window (2017-2021) and the locked window (2022-2026)?

Reads only public factor returns (Ken French five factors and momentum) and the four A-3 ETFs,
plus the factor betas already written in the A-3 discovery and locked reports. It evaluates no
signal and fits nothing, so it adds no ledger row. Complete calendar months only.

For each window it reports the monthly mean of each factor (Newey-West t) and of QUAL, SPHQ and
RSP minus SPY, then splits A-3's active return into alpha plus beta times factor mean, using that
window's own betas.

Usage:  python scripts/s2_regime_check.py
Writes reports/s2_review/regime_check.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd

from pts import evaluate as ev
from pts.data.store import load_snapshot, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = {"discovery": ("2017-01-01", "2021-12-31"), "locked": ("2022-01-01", "2026-11-30")}
FACTORS = ["mkt_rf", "smb", "hml", "rmw", "cma", "mom"]
A3 = {
    "discovery": ROOT / "reports/a3/a3_discovery__20261216-5cad21be81a9.json",
    "locked": ROOT / "reports/a3/a3_confirm__20261216-5cad21be81a9.json",
}


def monthly_factors(bench: dict) -> pd.DataFrame:
    f = bench["factors5"].set_index("session")
    if "momentum_factor" in bench:
        f = f.join(bench["momentum_factor"].set_index("session")[["mom"]], how="inner")
    f.index = pd.to_datetime(f.index).as_unit("ns")
    cols = [c for c in FACTORS if c in f]
    return (1 + f[cols]).resample("ME").prod() - 1


def etf_spreads(bench: dict) -> pd.DataFrame:
    bars = bench["bars"]
    close = bars.pivot_table(index="session", columns="symbol", values="close")
    close.index = pd.to_datetime(close.index).as_unit("ns")
    m = close.resample("ME").last().pct_change()
    return pd.DataFrame({f"{s}_minus_SPY": m[s] - m["SPY"] for s in ("QUAL", "SPHQ", "RSP") if s in m})


def stat(s: pd.Series) -> dict:
    s = s.dropna()
    r = ev.nw_mean(s)
    return {"mean": float(r["mean"]), "t": float(r["t"]), "n": int(r["n"])}


def diff_t(a: dict, b: dict) -> float | None:
    """t of the difference of two window means, treating the windows as independent."""
    se = [abs(x["mean"] / x["t"]) if x.get("t") else None for x in (a, b)]
    if None in se or not all(np.isfinite(se)):
        return None
    den = float(np.hypot(*se))
    return (b["mean"] - a["mean"]) / den if den else None


def attribution(disc: dict, lock: dict, f_disc: dict, f_lock: dict) -> dict:
    """Split the change in A-3's monthly active return between the windows into
    alpha (change in intercept), premium (discovery betas x change in factor means) and exposure
    (change in betas x locked factor means). The three add up to the change in the fitted active
    return; the gap to the realised change is left as 'unexplained'. Descriptive: the betas come from
    one regression per window, and no window's betas are known in advance."""
    bd, bl = disc["betas"], lock["betas"]
    cols = [c for c in bd if c in bl and c in f_disc and c in f_lock]
    premium = {c: bd[c] * (f_lock[c]["mean"] - f_disc[c]["mean"]) for c in cols}
    exposure = {c: (bl[c] - bd[c]) * f_lock[c]["mean"] for c in cols}
    d_alpha = lock["alpha_monthly"] - disc["alpha_monthly"]
    d_active = lock["active_mean"] - disc["active_mean"]
    explained = d_alpha + sum(premium.values()) + sum(exposure.values())
    out = {
        "change_in_active": d_active,
        "alpha": d_alpha,
        "premium": sum(premium.values()),
        "exposure": sum(exposure.values()),
        "unexplained": d_active - explained,
        "premium_by_factor": premium,
        "exposure_by_factor": exposure,
    }
    ta, tb = disc.get("alpha_t"), lock.get("alpha_t")
    if ta and tb and disc["alpha_monthly"] and lock["alpha_monthly"]:
        se = np.hypot(disc["alpha_monthly"] / ta, lock["alpha_monthly"] / tb)
        out["alpha_change_t"] = d_alpha / se if se else None
    elif ta and disc["alpha_monthly"]:
        out["alpha_change_t_lower_bound"] = d_alpha / abs(disc["alpha_monthly"] / ta)
    return out


def main() -> int:
    _, bench = load_snapshot(resolve_snapshot("latest:a3_benchmarks_v1"))
    fac = monthly_factors(bench)
    spr = etf_spreads(bench)
    out: dict = {"note": "complete months only; no signal evaluated", "windows": {}}
    for w, (a, b) in WINDOWS.items():
        sl = slice(pd.Timestamp(a), pd.Timestamp(b))
        res = {
            "factors": {c: stat(fac.loc[sl, c]) for c in fac},
            "etf_spreads": {c: stat(spr.loc[sl, c]) for c in spr},
        }
        if A3[w].exists():
            p = json.loads(A3[w].read_text())["portfolios"]["primary"]
            afe = p.get("active_factor_exposure") or {}
            betas = afe.get("betas", {})
            contrib = {c: betas[c] * res["factors"][c]["mean"] for c in betas if c in res["factors"]}
            res["a3_active_split_per_month"] = {
                "active_mean": p["active_vs_benchmark"]["mean"],
                "alpha_monthly": afe.get("alpha", 0.0) * 21,
                "alpha_t": afe.get("alpha_t"),
                "factor_contributions": contrib,
                "factor_total": sum(contrib.values()),
                "betas": betas,
            }
        out["windows"][w] = res
    d, lk = out["windows"]["discovery"]["factors"], out["windows"]["locked"]["factors"]
    out["factor_mean_change_t"] = {c: diff_t(d[c], lk[c]) for c in d if c in lk}
    sd = out["windows"]["discovery"].get("a3_active_split_per_month")
    sl_ = out["windows"]["locked"].get("a3_active_split_per_month")
    if sd and sl_:
        out["a3_attribution"] = attribution(sd, sl_, d, lk)
    print("factor | discovery mean/mo (t) | locked mean/mo (t)")
    for c in d:
        print(f"  {c:7s} {d[c]['mean']:+.4f} ({d[c]['t']:+.2f}) | {lk[c]['mean']:+.4f} ({lk[c]['t']:+.2f})")
    for w in WINDOWS:
        for c, s in out["windows"][w]["etf_spreads"].items():
            print(f"  {w:9s} {c:14s} {s['mean']:+.4f} ({s['t']:+.2f})")
        sp = out["windows"][w].get("a3_active_split_per_month")
        if sp:
            print(
                f"  {w:9s} A-3 active {sp['active_mean']:+.4f} = alpha {sp['alpha_monthly']:+.4f}"
                f" + factors {sp['factor_total']:+.4f}"
            )
    for c, t in out["factor_mean_change_t"].items():
        print(f"  change in {c:7s} mean, t {t:+.2f}" if t is not None else f"  change in {c}: n/a")
    at = out.get("a3_attribution")
    if at:
        print(
            f"  A-3 change in active {at['change_in_active']:+.4f}/mo = alpha {at['alpha']:+.4f}"
            f" + premium {at['premium']:+.4f} + exposure {at['exposure']:+.4f}"
            f" + unexplained {at['unexplained']:+.4f}"
        )
    path = ROOT / "reports/s2_review/regime_check.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
