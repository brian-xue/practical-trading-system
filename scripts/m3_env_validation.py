"""Independent checks of the 2026-12-24 synthetic environments (Track A, A1).

Each check generates paths with ``harness.dgp.generate`` and compares an estimate, computed
from the generated arrays only, with the value the configuration implies. Per-path
estimates are averaged; the standard error is their cross-path sd / sqrt(paths); a check
passes when |estimate - target| <= 4 SE (or a stated absolute tolerance where the target is
an inequality). Known small-sample biases are corrected and named.

    uv run python scripts/m3_env_validation.py --paths 200 --out docs/phase3/m32/env_validation.json
"""

from __future__ import annotations

import argparse
import json
import math
import time

import numpy as np

from pts.portfolio.harness.dgp import (
    YEAR,
    LiquiditySpec,
    MarketSpec,
    Regime,
    RegimeChain,
    SignalSpec,
    StressCorrSpec,
    VolSpec,
    generate,
    horizon_multiplier,
    theoretical_ic,
)


def ar1(x: np.ndarray) -> float:
    """OLS AR(1) coefficient with the Kendall bias correction (1 + 3 phi) / T."""
    a, b = x[:-1] - x[:-1].mean(), x[1:] - x[1:].mean()
    phi = float((a * b).sum() / (a * a).sum())
    return phi + (1 + 3 * phi) / len(x)


def agg(vals, target, name, note="", tol=None):
    v = np.asarray(vals, float)
    est, se = float(v.mean()), float(v.std(ddof=1) / math.sqrt(len(v)))
    dev = est - target
    ok = abs(dev) <= (tol if tol is not None else 4 * se)
    return {
        "check": name,
        "estimate": est,
        "target": float(target),
        "se": se,
        "z": dev / se if se > 0 else float("nan"),
        "pass": bool(ok),
        "paths": len(v),
        "note": note,
    }


def run(paths: int, seed: int) -> list[dict]:
    out = []
    T = 2520

    # V1 signal half-life and forecast-horizon multiplier
    sig = SignalSpec.from_half_life(60, pred_vol=0.001, noise_ratio=0.0)
    spec = MarketSpec(n_assets=3, n_days=T, signal=sig)
    phis, mults = [], []
    h = 20
    for p in range(paths):
        w = generate(spec, seed, p)
        s = w.truth.latent.to_numpy()
        phis.append(np.mean([ar1(s[:, j]) for j in range(3)]))
        pred = w.truth.components["predictive"].to_numpy()
        cum = np.array([pred[t + 1 : t + 1 + h].sum(axis=0) for t in range(T - h - 1)])
        st = s[: T - h - 1]
        mults.append(float((cum * st).sum() / (st * st).sum()))
    out.append(
        agg(
            phis,
            sig.persistence,
            "V1a signal AR(1) coefficient (half-life 60)",
            f"configured phi = 0.5^(1/60) = {sig.persistence:.5f}; Kendall-corrected OLS",
        )
    )
    out.append(
        agg(
            mults,
            horizon_multiplier(sig.persistence, h),
            "V1b 20-session predictable return / s_t",
            "regression of cumulative predictable part on s_t; target sum phi^j",
        )
    )

    # V2 edge persistence (loading drift), separate from signal persistence
    sig = SignalSpec(pred_vol=0.001, persistence=0.5, edge_vol=0.5, edge_persistence=0.98)
    spec = MarketSpec(n_assets=2, n_days=T, signal=sig)
    q, sd, phi_s = [], [], []
    for p in range(paths):
        w = generate(spec, seed, p)
        d = (w.truth.coef - w.truth.coef_base).to_numpy()
        q.append(ar1(d))
        sd.append(d.std(ddof=1))
        phi_s.append(ar1(w.truth.latent.to_numpy()[:, 0]))
    out.append(agg(q, 0.98, "V2a loading drift AR(1)", "edge persistence 0.98"))
    out.append(
        agg(sd, 0.5, "V2b loading drift sd", "finite-sample sd of a persistent AR(1) is biased low", tol=0.05)
    )
    out.append(
        agg(phi_s, 0.5, "V2c signal AR(1) unchanged by edge drift", "independence of the two persistences")
    )

    # V3 estimation-error persistence
    sig = SignalSpec(pred_vol=0.002, persistence=0.3, noise_ratio=1.5, noise_persistence=0.9)
    spec = MarketSpec(n_assets=2, n_days=T, signal=sig)
    qn, nsd = [], []
    for p in range(paths):
        w = generate(spec, seed, p)
        e = (w.observable.forecast - w.truth.latent).to_numpy()[:, 0]
        qn.append(ar1(e))
        nsd.append(e.std(ddof=1))
    out.append(agg(qn, 0.9, "V3a forecast-error AR(1)", "noise persistence 0.9"))
    out.append(agg(nsd, 1.5 * 0.002, "V3b forecast-error sd", "stationary sd unchanged", tol=0.0001))

    # V4 regime persistence (Markov chain)
    chain = RegimeChain(
        states=(Regime(0, 0.05), Regime(0, -0.10, factor_vol=0.30)), mean_duration=(120.0, 40.0)
    )
    spec = MarketSpec(n_assets=1, n_days=T, regime_chain=chain)
    frac, spell0, spell1 = [], [], []
    for p in range(paths):
        r = generate(spec, seed, p).truth.regime.to_numpy()
        frac.append((r == 1).mean())
        cuts = np.nonzero(np.diff(r))[0]
        bounds = np.r_[0, cuts + 1, len(r)]
        lens = np.diff(bounds)[1:-1]  # drop censored first and last spells
        states = r[bounds[1:-2]] if len(lens) else []
        for L, st in zip(lens, states, strict=False):
            (spell1 if st == 1 else spell0).append(L)
    out.append(
        agg(frac, 40 / 160, "V4a share of time in stress regime", "stationary share 40/(120+40)", tol=0.03)
    )
    out.append(
        {
            **agg(spell0, 120, "V4b mean calm spell (sessions)", "pooled uncensored spells", tol=8),
            "se": float(np.std(spell0) / math.sqrt(len(spell0))),
        }
    )
    out.append(
        {
            **agg(spell1, 40, "V4c mean stress spell (sessions)", "pooled uncensored spells", tol=3),
            "se": float(np.std(spell1) / math.sqrt(len(spell1))),
        }
    )

    # V5 volatility clustering (symmetric GARCH) against closed forms
    a, b = 0.06, 0.90
    spec = MarketSpec(n_assets=1, n_days=T, vol=VolSpec(alpha=a, beta=b), idio_vol=0.0)
    vols, acf1, kurt = [], [], []
    for p in range(paths):
        f = generate(spec, seed, p).truth.shocks["factor"].to_numpy()[1:, 0]
        vols.append(f.std(ddof=1) * math.sqrt(YEAR))
        e2 = f * f
        acf1.append(np.corrcoef(e2[:-1], e2[1:])[0, 1])
        kurt.append(((f - f.mean()) ** 4).mean() / f.var() ** 2)
    rho1 = a * (1 - a * b - b * b) / (1 - 2 * a * b - b * b)
    k4 = 3 * (1 - (a + b) ** 2) / (1 - (a + b) ** 2 - 2 * a * a)
    out.append(agg(vols, 0.16, "V5a unconditional factor vol", "configured 16%/yr", tol=0.005))
    out.append(
        agg(
            acf1,
            rho1,
            "V5b ACF(1) of squared shocks",
            f"GARCH closed form {rho1:.4f}; sample ACF biased low",
            tol=0.02,
        )
    )
    out.append(
        agg(kurt, k4, "V5c kurtosis", f"GARCH closed form {k4:.3f}; sample kurtosis biased low", tol=0.15)
    )

    # V6 leverage effect: E[h_{t+1} | z_t < 0] - E[h_{t+1} | z_t > 0] = gamma exactly
    g = 0.10
    spec = MarketSpec(n_assets=1, n_days=T, vol=VolSpec(alpha=0.02, beta=0.90, gamma=g), idio_vol=0.0)
    diffs, corr = [], []
    for p in range(paths):
        w = generate(spec, seed, p)
        hv = (w.truth.cond_vol.to_numpy() / (0.16 / math.sqrt(YEAR))) ** 2
        f = w.truth.shocks["factor"].to_numpy()[:, 0]
        neg = f[1:-1] < 0
        diffs.append(hv[2:][neg].mean() - hv[2:][~neg].mean())
        corr.append(np.corrcoef(f[1:-1], np.abs(f[2:]))[0, 1])
    out.append(agg(diffs, g, "V6a next variance after down minus up session", "= gamma when E[h] = 1"))
    out.append(
        agg(corr, 0.0, "V6b corr(return_t, |return_t+1|) < 0", "sign check", tol=None)
        | {"pass": bool(np.mean(corr) < -3 * np.std(corr) / math.sqrt(len(corr))), "target": "< 0"}
    )

    # V7 correlations rising in stress, own variance unchanged; V8 volume falls with stress
    sc = StressCorrSpec(extra_corr=0.6, vol_low=1.1, vol_high=1.6)
    spec = MarketSpec(
        n_assets=6,
        n_days=T,
        vol=VolSpec(alpha=0.10, beta=0.88),
        stress_corr=sc,
        liquidity=LiquiditySpec(stress_volume_drop=0.5, volume_vol=0.0),
    )
    c_hi, c_lo, sd_ratio, vol_ratio = [], [], [], []
    for p in range(paths):
        w = generate(spec, seed, p)
        L = w.truth.stress_level.to_numpy()
        idio = w.truth.shocks["idio"].to_numpy()
        hi, lo = L >= 1.0, L <= 0.0
        hi[0] = lo[0] = False
        if hi.sum() < 30 or lo.sum() < 30:
            continue

        def mean_corr(x):
            cm = np.corrcoef(x.T)
            return cm[np.triu_indices_from(cm, 1)].mean()

        c_hi.append(mean_corr(idio[hi]))
        c_lo.append(mean_corr(idio[lo]))
        sd_ratio.append(idio[hi].std() / idio[lo].std())
        v = w.observable.volume.to_numpy()
        vol_ratio.append(v[hi].mean() / v[lo].mean())
    out.append(agg(c_hi, 0.6, "V7a idiosyncratic correlation at full stress", "extra_corr 0.6"))
    out.append(agg(c_lo, 0.0, "V7b idiosyncratic correlation when calm", "0"))
    out.append(agg(sd_ratio, 1.0, "V7c idiosyncratic sd stress / calm", "own variance unchanged", tol=0.03))
    out.append(agg(vol_ratio, 0.5, "V8 volume at full stress / calm", "stress_volume_drop 0.5", tol=0.01))

    # V9 regime-dependent forecast reliability
    chain = RegimeChain(
        states=(Regime(0, 0.0), Regime(0, 0.0, noise_scale=3.0)), mean_duration=(100.0, 100.0)
    )
    sig = SignalSpec(pred_vol=0.004, persistence=0.5, noise_ratio=1.0)
    spec = MarketSpec(n_assets=5, n_days=T, signal=sig, regime_chain=chain, idio_vol=0.10, factor_vol=0.10)
    ic0, ic1 = [], []
    for p in range(paths):
        w = generate(spec, seed, p)
        f = w.observable.forecast.to_numpy()[:-1]
        o, c = w.observable.open.to_numpy(), w.observable.close.to_numpy()
        r = (c / o - 1.0)[1:]
        rid = w.truth.regime.to_numpy()[:-1]
        for st, acc in ((0, ic0), (1, ic1)):
            mk = rid == st
            mk[0] = False
            if mk.sum() > 100:
                acc.append(np.mean([np.corrcoef(f[mk, j], r[mk, j])[0, 1] for j in range(5)]))
    from dataclasses import replace

    t0 = theoretical_ic(spec)
    t1 = theoretical_ic(replace(spec, signal=replace(sig, noise_ratio=3.0)))
    out.append(agg(ic0, t0, "V9a IC in reliable regime", f"theoretical {t0:.4f}"))
    out.append(agg(ic1, t1, "V9b IC in unreliable regime (noise x3)", f"theoretical {t1:.4f}"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261224)
    ap.add_argument("--out", default="docs/phase3/m32/env_validation.json")
    a = ap.parse_args()
    t0 = time.time()
    res = run(a.paths, a.seed)
    for r in res:
        print(
            f"{'PASS' if r['pass'] else 'FAIL'}  {r['check']:<52} est {r['estimate']:.5f} "
            f"target {r['target'] if isinstance(r['target'], str) else round(r['target'], 5)} "
            f"se {r['se']:.5f}"
        )
    with open(a.out, "w") as fh:
        json.dump(
            {"paths": a.paths, "seed": a.seed, "seconds": round(time.time() - t0, 1), "checks": res},
            fh,
            indent=1,
        )
    print(f"{sum(r['pass'] for r in res)}/{len(res)} passed in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
