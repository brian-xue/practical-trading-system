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
                "factor_contributions": contrib,
                "factor_total": sum(contrib.values()),
                "betas": betas,
            }
        out["windows"][w] = res
    d, lk = out["windows"]["discovery"]["factors"], out["windows"]["locked"]["factors"]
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
    path = ROOT / "reports/s2_review/regime_check.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
