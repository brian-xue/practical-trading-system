"""Post hoc work on the surprises of the main grid. Not declared in advance.

python scripts/ps_posthoc.py timing premium drawdown flip recovery
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

from pts.research.position_sizing import engine, envs, policies, summary  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "docs/position_sizing/results"
RULES = ["cash", "ew", "voltarget", "ddcontrol"]
SEED = 890000
WORKERS = 4
E = envs.Env


def _job(args):
    env, names, i = args
    return env.name, engine.evaluate(envs.generate(env, SEED + i, 50), names)


def _run(cases: list[envs.Env], names: list[str], chunks: int) -> dict:
    jobs = [(e, names, i) for e in cases for i in range(chunks)]
    with ProcessPoolExecutor(WORKERS) as ex:
        got = list(ex.map(_job, jobs))
    out = {}
    for e in cases:
        parts = [r for n, r in got if n == e.name]
        res = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        s = summary.summarise(res, names)
        keys = ("growth", "exposure", "vol", "sharpe", "max_dd", "turnover", "w_median", "w_p5")
        gaps = ("vs_ew", "vs_same_exposure", "dd_vs_same_exposure", "vs_same_risk", "dd_vs_same_risk")
        out[e.name] = {n: {k: s[n][k] for k in keys + gaps} for n in names}
    return {"paths": 50 * chunks, "cases": out}


def timing() -> dict:
    """When do volatility targeting and drawdown control add growth at the same exposure?

    Bear markets have the same volatility jump in every case. What varies is how bad
    their returns are and how long they last.
    """
    cases = [E(f"drop{int(100 * d)}_bear12", regime=True, regime_drop=d) for d in (0.0, 0.06, 0.12, 0.18)]
    cases += [E(f"drop18_bear{b}", regime=True, regime_bear_m=b) for b in (2, 4, 24)]
    return _run(cases, RULES, 12)


def premium() -> dict:
    """The same rules when calm and wild months earn the same premium, or one priced by risk."""
    cases = [
        E("same_premium", vol_ar=0.90, vol_sd=0.45),
        E("premium_follows_variance", vol_ar=0.90, vol_sd=0.45, vol_priced=True),
        E("fast_volatility", vol_ar=0.50, vol_sd=0.45),
        E("slow_volatility", vol_ar=0.97, vol_sd=0.45),
    ]
    return _run(cases, RULES, 12)


def _loss_job(args):
    env, floor, mult, years, i = args
    # each job sets the rule afresh, so nothing leaks between cases run by the same worker
    policies.CALLBACKS["ddcontrol"] = partial(policies.drawdown_control, floor=floor, mult=mult)
    return engine.evaluate(
        envs.generate(env, SEED + 5000 + i, 50, eval_years=years), ["cash", "ew", "ddcontrol"]
    )


def _equal_at_drawdown(res: dict, target: float, stat) -> float:
    """Constant exposure at which equal weight shows the same drawdown statistic."""
    dd = summary.IX["max_dd"]
    if stat(res["ew"][:, dd]) >= target:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(25):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if stat(engine.matched(res, mid)[:, dd]) > target else (lo, mid)
    return lo


def drawdown() -> dict:
    """Drawdown control against a constant exposure with the same bad-case drawdown.

    The bad case is the 5th percentile of maximum drawdown. Floors, multipliers, horizons
    and environments vary one at a time around the setting used in the main grid.
    """
    mixed = envs.MIXED
    crash = E("crashes", crash_rate=0.12, crash_size=-0.30)
    zero = E("zero", premium=0.0)
    drift = E("drift")
    cases = [(f"mixed_floor{int(100 * f)}", mixed, f, 4.0, 20) for f in (0.65, 0.75, 0.85)]
    cases += [(f"mixed_mult{m}", mixed, 0.75, float(m), 20) for m in (2, 6)]
    cases += [(f"mixed_{y}y", mixed, 0.75, 4.0, y) for y in (5, 10)]
    cases += [(f"{e.name}_floor75", e, 0.75, 4.0, 20) for e in (drift, zero, crash)]
    jobs = [(e, f, m, y, i) for _, e, f, m, y in cases for i in range(12)]
    with ProcessPoolExecutor(WORKERS) as ex:
        got = list(ex.map(_loss_job, jobs))
    g_, d_ = summary.IX["log_growth"], summary.IX["max_dd"]
    out = {}
    for c, (name, _, floor, _, _) in enumerate(cases):
        parts = got[12 * c : 12 * c + 12]
        res = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        r = res["ddcontrol"]
        row = {
            "exposure": float(r[:, summary.IX["exposure"]].mean()),
            "growth": float(r[:, g_].mean()),
            "growth_ew": float(res["ew"][:, g_].mean()),
            "dd_mean": float(r[:, d_].mean()),
            "dd_p5": float(np.quantile(r[:, d_], 0.05)),
            "dd_worst": float(r[:, d_].min()),
            "breach_rate": float((r[:, d_] < floor - 1).mean()),
            "breach_over_2_points": float((r[:, d_] < floor - 1.02).mean()),
        }
        for tag, stat in (("mean", np.mean), ("p5", lambda x: np.quantile(x, 0.05))):
            w = _equal_at_drawdown(res, stat(r[:, d_]), stat)
            m = engine.matched(res, w)
            row[f"same_{tag}_dd_exposure"] = w
            row[f"vs_same_{tag}_dd"] = summary.paired(r[:, g_], m[:, g_], 0.95)
        out[name] = row
    return {"paths": 600, "cases": out}


def _flip_job(args):
    flip, years, i = args
    env = E("flip" if flip else "stay", alpha_sd=0.06, alpha_flip=flip)
    return engine.evaluate(envs.generate(env, SEED + 7000 + i, 50, eval_years=years), FLIP_RULES)


FLIP_RULES = ["cash", "ew", "buyhold", "kelly50", "bayes50", "linear_sig"]


def flip() -> dict:
    """Past winners become losers when the evaluation opens: growth after 3, 5, 10 and 20 years."""
    cases = [(f, y) for f in (True, False) for y in (3, 5, 10, 20)]
    jobs = [(f, y, i) for f, y in cases for i in range(12)]
    with ProcessPoolExecutor(WORKERS) as ex:
        got = list(ex.map(_flip_job, jobs))
    out = {}
    for c, (f, y) in enumerate(cases):
        parts = got[12 * c : 12 * c + 12]
        res = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        s = summary.summarise(res, FLIP_RULES)
        keys = ("growth", "exposure", "vs_ew", "vs_same_exposure")
        out[f"{'flip' if f else 'stay'}_{y}y"] = {n: {k: s[n][k] for k in keys} for n in FLIP_RULES}
    return {"paths": 600, "cases": out}


RECOVERY_RULES = ["buyhold", "ew", "fixed60", "simple", "voltarget", "ddcontrol", "kelly50", "bayes50"]


def _recovery_job(i):
    """Same rules on fresh mixed paths, with the largest fall timed instead of the usual metrics."""
    engine.path_metrics = lambda nav, *_: np.column_stack([engine.recovery(nav), nav[:, -1]])
    panel = envs.generate(envs.MIXED, SEED + 9000 + i, 50)
    tg = policies.targets(panel, [r for r in RECOVERY_RULES if r not in policies.CALLBACKS], None)
    return {r: engine.run(panel, policies.CALLBACKS.get(r, tg.get(r))) for r in RECOVERY_RULES}


def recovery() -> dict:
    """How long the largest fall takes to happen and to be made good."""
    with ProcessPoolExecutor(WORKERS) as ex:
        got = list(ex.map(_recovery_job, range(16)))
    out = {}
    for r in RECOVERY_RULES:
        a = np.concatenate([g[r] for g in got])
        ok = a[:, 2] > 0
        out[r] = {
            "years_down": float(np.median(a[:, 0])),
            "share_recovered": float(ok.mean()),
            "years_back_if_recovered": float(np.median(a[ok, 1])),
            "years_waiting_if_not": float(np.median(a[~ok, 1])),
        }
    return {"paths": 800, "rules": out}


STUDIES = {"timing": timing, "premium": premium, "drawdown": drawdown, "flip": flip, "recovery": recovery}


def main() -> None:
    global WORKERS
    ap = argparse.ArgumentParser()
    ap.add_argument("studies", nargs="*", default=list(STUDIES))
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    WORKERS = a.workers
    for s in a.studies or STUDIES:
        body = {"label": "post hoc", "seed": SEED, **STUDIES[s]()}
        (OUT / f"posthoc_{s}.json").write_text(json.dumps(body, indent=1, default=float) + "\n")
        print(s, flush=True)


if __name__ == "__main__":
    main()
