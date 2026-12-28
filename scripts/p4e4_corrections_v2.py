"""Phase 4 Experiment 4, correction round v2: supplementary diagnostics (not confirmation results).

Run from the repository root (writes docs/phase4/exp4/results_v2/corrections_<name>.json):

    uv run python scripts/p4e4_corrections_v2.py              # all sections
    uv run python scripts/p4e4_corrections_v2.py income rebal # selected sections

Sections, each on the frozen confirmation seeds and path counts of the hypothesis it explains:
  * income: H7 tactical reserve vs immediate under correlated unemployment, steady income and the
    same income histories shuffled across paths; same market paths and the same $1,000 additive
    log floor in every arm. The interaction is (correlated - shuffled).
  * rebal: H6a / H6b selling rule held fixed while the allocation of incoming cash changes
    (proportional vs water-fill), next to the monthly calendar benchmark.
  * signals: H8b / H8c raw daily accuracy, accuracy of the 21-session mean the gate uses, bull
    base rate and regime persistence; H8d decision signs under the v1 (realised, whole-horizon)
    and v2 (stationary, ex ante) noise scales.
  * emg: H1b / H3b exposure timeline on the independent calibration paths: pre-trade close
    (v1 basis), post-fill open (v2 basis) and first post-fill close.

Uncertainty is the standard error across the frozen 1,000-path chunks unless stated otherwise.
"""

from __future__ import annotations

import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p4e4_confirm as R

from pts.portfolio.position import cashflow as CF
from pts.portfolio.position import exp4 as X
from pts.portfolio.position import policies4 as PL

OUT = Path(os.environ.get("P4E4_RESULTS", "docs/phase4/exp4/results_v2"))
PROTO = R.load_protocol()
HS = {h["id"]: h for h in PROTO["hypotheses"]}
WORKERS = int(os.environ.get("P4E4_WORKERS", "3"))


def _chunks(hid: str) -> range:
    return range(HS[hid]["paths"] // X.CHUNK)


def _se(v: np.ndarray) -> float:
    """SE of the mean across chunks: v is (chunks, paths)."""
    m = v.mean(1)
    return float(m.std(ddof=1) / np.sqrt(len(m)))


def _cell(hid: str, k: int, signal=None):
    h = HS[hid]
    s = X.chunk_seed(h["seed"], k)
    tg = X.target_of(h["env"], h["years"]) if h["env"] in X.MULTI_ENVS else None
    mk = X.market(h["env"], h["years"], s, X.CHUNK, signal)
    return h, s, tg, mk, R.flows(h["flows"], tg)(mk, s)


# ----------------------------------------------------------------------------- income (H7)


def _income(k: int) -> np.ndarray:
    h, s, _, mk, f = _cell("H7", k)
    assert not np.any(f.withdraw)
    steady = X.flows_monthly(HS["H7"]["flows"]["income"]["base"])(mk, s)
    # same income histories, re-assigned to other market paths of the chunk (cyclic shift):
    # same distribution of total and timing of income, no link to that path's drawdowns
    shuffled = CF.Flows(contrib=np.roll(f.contrib, 1, axis=0))
    floor = h["floor"]
    rows = []
    for fl in (f, steady, shuffled):
        x = CF.run(R.policy(h["x"])(), mk, fl, CF.CFExec())
        b = CF.run(R.policy(h["b"])(), mk, fl, CF.CFExec())
        rows.append(100 * (np.log(x.liquidation + floor) - np.log(b.liquidation + floor)))
        rows.append(100 * (np.log(x.liquidation) - np.log(b.liquidation)))
        rows.append(x.contrib)
    return np.stack(rows)


def income(pool) -> dict:
    a = np.stack(pool.map(_income, _chunks("H7")))  # (chunks, 9, paths)
    names = ("correlated", "steady", "shuffled")
    out = {
        "hypothesis": "H7",
        "paths": HS["H7"]["paths"],
        "floor": HS["H7"]["floor"],
        "units": "log points x100",
    }
    for i, n in enumerate(names):
        out[n] = {
            "d_log_floor": float(a[:, 3 * i].mean()),
            "se_floor": _se(a[:, 3 * i]),
            "d_log_nofloor": float(a[:, 3 * i + 1].mean()),
            "se_nofloor": _se(a[:, 3 * i + 1]),
            "mean_contrib": float(a[:, 3 * i + 2].mean()),
        }
    for tag, j in (("floor", 0), ("nofloor", 1)):
        c, s, u = a[:, j], a[:, 3 + j], a[:, 6 + j]
        out[f"correlated_minus_steady_{tag}"] = {"d": float((c - s).mean()), "se": _se(c - s)}
        out[f"interaction_correlated_minus_shuffled_{tag}"] = {"d": float((c - u).mean()), "se": _se(c - u)}
        out[f"shuffled_minus_steady_{tag}"] = {"d": float((u - s).mean()), "se": _se(u - s)}
    out["margin_log_points"] = 100 * PROTO["margin"]
    return out


# ----------------------------------------------------------------------------- rebalancing (H6)

ARMS = (
    ("monthly_prop", "monthly", "prop"),
    ("no_sale_prop", "contrib", "prop"),
    ("no_sale_waterfill", "contrib", "waterfill"),
    ("band5_prop", "contrib_first", "prop"),
    ("band5_waterfill", "contrib_first", "waterfill"),
)
METRICS = (
    "liquidation",
    "cost_dollars",
    "cost_bp_of_capital",
    "cost_bp_of_start",
    "sold_over_capital",
    "sold_over_start",
    "realized_over_capital",
    "te_pct",
    "drift_max_pp",
    "n_sells",
)


def _rebal(arg) -> np.ndarray:
    hid, k = arg
    _h, _s, tg, mk, f = _cell(hid, k)
    start = f.holdings0
    rows = []
    for _, mode, alloc in ARMS:
        r = CF.run(PL.FixedMix(1.0, tg, mode, alloc, band=0.05), mk, f, CF.CFExec(), target=tg)
        cost = r.spread + r.commission
        rows.append(
            np.stack(
                [
                    r.liquidation,
                    cost,
                    1e4 * cost / r.contrib,
                    1e4 * cost / start,
                    r.sold / r.contrib,
                    r.sold / start,
                    r.realized / r.contrib,
                    100 * r.te_cov,
                    100 * r.drift_max,
                    r.n_sells,
                ]
            )
        )
    return np.stack(rows)  # (arms, metrics, paths)


def rebal(pool) -> dict:
    out = {
        "denominators": {
            "capital": "starting holdings + all deposits (CFResult.contrib)",
            "start": "starting holdings only (holdings0)",
            "cost": "spread + commission, all trades over the ten years",
            "te_pct": "mean ex-ante tracking error vs target, annualised, percent",
            "drift_max_pp": "largest absolute weight deviation over the horizon, percentage points",
        }
    }
    for hid in ("H6a", "H6b"):
        a = np.stack(pool.map(_rebal, [(hid, k) for k in _chunks(hid)]))  # (chunks, arms, metrics, paths)
        h = HS[hid]
        cell = {
            "starting_holdings": h["flows"]["holdings"],
            "monthly_deposit": h["flows"]["amount"],
            "deposits_total": h["flows"]["amount"] * (12 * h["years"]),
            "frozen_x": h["x"],
            "arms": {},
        }
        for i, (name, mode, alloc) in enumerate(ARMS):
            cell["arms"][name] = {"mode": mode, "alloc": alloc} | {
                m: float(a[:, i, j].mean()) for j, m in enumerate(METRICS)
            }
        lw = np.log(a[:, :, 0])
        idx = {n: i for i, (n, _, _) in enumerate(ARMS)}

        def d(p, q, lw=lw, idx=idx):
            v = 100 * (lw[:, idx[p]] - lw[:, idx[q]])
            return {"d_log": float(v.mean()), "se": _se(v)}

        cell["paired_d_log_x100"] = {
            "no_sale_prop_vs_monthly (selling rule)": d("no_sale_prop", "monthly_prop"),
            "no_sale_waterfill_vs_no_sale_prop (allocation, no sales)": d(
                "no_sale_waterfill", "no_sale_prop"
            ),
            "band5_prop_vs_monthly (selling rule)": d("band5_prop", "monthly_prop"),
            "band5_waterfill_vs_band5_prop (allocation, same band)": d("band5_waterfill", "band5_prop"),
            "no_sale_waterfill_vs_monthly (H6a)": d("no_sale_waterfill", "monthly_prop"),
            "band5_waterfill_vs_monthly (H6b)": d("band5_waterfill", "monthly_prop"),
        }
        out[hid] = cell
    return out


# ----------------------------------------------------------------------------- signals (H8)


def _regime(arg) -> np.ndarray:
    hid, k = arg
    h = HS[hid]
    s = X.chunk_seed(h["seed"], k)
    m = X.market(h["env"], h["years"], s, X.CHUNK, h["signal"])
    dates = slice(X.WARM - 1, -1)  # decision closes: t0 .. last close before the end
    good = m.truth["state"][:, dates] == 0
    z = m.signal[:, dates]
    sm = PL._rolling_mean(m.signal, 21)[:, dates]
    st = m.truth["state"][:, dates]
    switches = (np.diff(st, axis=1) != 0).sum(1)
    return np.array(
        [good.mean(), ((z > 0) == good).mean(), ((sm > 0) == good).mean(), switches.mean(), st.shape[1]]
    )


def _value(k: int) -> np.ndarray:
    h = HS["H8d"]
    s = X.chunk_seed(h["seed"], k)
    m = X.market(h["env"], h["years"], s, X.CHUNK, h["signal"])
    Xt = m.truth["X"]
    v1 = -R.E4.valuation_signal(Xt, float(np.std(Xt[:, X.WARM :])), h["signal"]["noise"], s)
    dates = slice(X.WARM - 1, -1)
    changed = ((v1[:, dates] > 0) != (m.signal[:, dates] > 0)).mean(1)
    return np.array([changed.mean(), float(np.std(Xt[:, X.WARM :]))])


def signals(pool) -> dict:
    out = {}
    for hid in ("H8b", "H8c"):
        h = HS[hid]
        v = np.mean(pool.map(_regime, [(hid, k) for k in _chunks(hid)]), 0)
        sp, _ = X.single_env(h["env"], h["years"])
        p_bb, p_rr = sp.trans[0][0], sp.trans[1][1]
        out[hid] = {
            "stated_raw_accuracy": h["signal"]["accuracy"],
            "bull_share_realised": float(v[0]),
            "bull_share_stationary": float((1 - p_rr) / ((1 - p_bb) + (1 - p_rr))),
            "raw_daily_accuracy": float(v[1]),
            "accuracy_21_session_mean": float(v[2]),
            "accuracy_always_bull": float(v[0]),
            "mean_bull_duration_sessions": float(1 / (1 - p_bb)),
            "mean_bear_duration_sessions": float(1 / (1 - p_rr)),
            "regime_switches_per_path": float(v[3]),
            "decision_sessions_per_path": int(v[4]),
        }
    h = HS["H8d"]
    v = np.array(pool.map(_value, _chunks("H8d")))
    st = X.single_env(h["env"], h["years"])[0].states[0]
    out["H8d"] = {
        "v2_scale_stationary_sd": X.value_noise_scale(h["env"], h["years"]),
        "v1_scale_realised_sd_mean": float(v[:, 1].mean()),
        "half_life_sessions": st.x_hl,
        "share_decision_signs_changed": float(v[:, 0].mean()),
    }
    return out


# ----------------------------------------------------------------------------- EMG timeline (H1b, H3b)


def _timeline(arg) -> np.ndarray:
    hid, b, k = arg
    h = HS[hid]
    s = X.chunk_seed(h["seed"] * 31 + 1000 + b, k)  # the calibration seeds of X.calibrate
    mk = X.market(h["env"], h["years"], s, X.CHUNK)
    fl = R.flows(h["flows"])(mk, s)
    r = CF.run(R.policy(h["x"])(), mk, fl, CF.CFExec(record_paths=tuple(range(mk.P))))
    M = r.monthly_exp_post.shape[1]
    return np.stack(
        [
            r.monthly_exp[:, :M].mean(0),  # close 21m, before that close's orders (v1)
            r.monthly_exp_post.mean(0),  # open 21m+1, after its fills (v2)
            r.traj["exp"][:, :: CF.MONTH][:, :M].mean(0),  # first close after the fills
        ]
    )


def emg(pool) -> dict:
    out = {}
    K = PROTO["k_cal"]
    per = PROTO["paths_cal"] // K // X.CHUNK
    for hid in ("H1b", "H3b"):
        a = np.mean(pool.map(_timeline, [(hid, b, k) for b in range(K) for k in range(per)]), 0)
        out[hid] = {
            "pre_trade_close_v1": a[0].tolist(),
            "post_fill_open_v2": a[1].tolist(),
            "first_post_fill_close": a[2].tolist(),
            "mean_abs_gap_v2_vs_close_pp": float(100 * np.abs(a[1] - a[2]).mean()),
            "mean_gap_v1_vs_v2_pp": float(100 * (a[0] - a[1]).mean()),
        }
    return out


SECTIONS = {"income": income, "rebal": rebal, "signals": signals, "emg": emg}


def _r(x):
    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else round(float(x), 7)
    if isinstance(x, np.integer):
        return int(x)
    return x


def main(argv: list[str]) -> None:
    want = argv or list(SECTIONS)
    OUT.mkdir(parents=True, exist_ok=True)
    with Pool(WORKERS) as pool:
        for name in want:
            t = time.time()
            res = SECTIONS[name](pool)
            (OUT / f"corrections_{name}.json").write_text(json.dumps(_r(res), indent=1))
            print(f"{name}: {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
