"""C-1 primary family run: H-E1 (material agreements, core) and H-N2 (direct obligations).

Pre-registration: docs/prereg/C1_PRIMARY_FAMILY.md. Config: configs/experiments/c1_primary.yaml.

Three modes:

  plan        counts, overlap and the analytical power table from the binding C-0 eligible-power
              report named in the config (SHA-256 and snapshot ids checked). Reads no prices and
              no returns.
  synthetic   the whole pipeline on a generated panel with planted effects (smoke test and the
              output schema). Reads no market data.
  inputs      builds the real event list and price panel and runs the same preflight checks as
              real mode (counts, event-set hash, entry opens, SPY, snapshots, corrections), then
              stops: no abnormal return, mean or test is computed. Exits non-zero on any problem.
  real        the pre-registered run on real returns. Refuses unless: the git tree is clean, the
              pre-registration says FROZEN, --prereg-sha256 matches the file, the config hash
              matches the one written in it, every snapshot is an exact id, no earlier attempt is
              in the ledger, and the preflight passes. Takes no --draws, --seed, --config or --out:
              the frozen config fixes every parameter. Everything after 2021-12-31 is cut before
              any price is read. The ledger gets an attempt row before the first return is computed
              and an outcome row (completed or failed) after.

  uv run python scripts/c1_primary.py plan
  uv run python scripts/c1_primary.py synthetic --draws 2000
  uv run python scripts/c1_primary.py inputs
  uv run python scripts/c1_primary.py real --prereg-sha256 <sha>     # only after approval
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from pts import evaluate as ev  # noqa: E402
from pts import ledger  # noqa: E402
from pts.locked import DISCOVERY_END  # noqa: E402
from pts.methods import c1_event as c1  # noqa: E402

CONFIG = ROOT / "configs" / "experiments" / "c1_primary.yaml"
OUT = ROOT / "reports" / "c1"
LEDGER = ROOT / "ledger" / "trials.jsonl"
REAL_FORBIDDEN_ARGS = ("config", "draws", "seed", "out")
ATTEMPT = {"hypothesis": "C1", "purpose": "historical_primary_family"}
OUTCOME = "C1-outcome"
SCHEMA_VERSION = 1
HYPS = ("H-E1", "H-N2")


# ------------------------------------------------------------------------- helpers


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def config_sha256(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()


def guard_discovery(px: c1.Prices, bench: c1.Prices) -> None:
    """Nothing after the end of discovery may reach the run."""
    for name, p in (("prices", px), ("benchmark", bench)):
        if len(p.close.index) and p.close.index.max() > DISCOVERY_END:
            raise RuntimeError(f"{name} reach {p.close.index.max().date()}: the 2022-2026 window is locked")


def check_real_run_allowed(prereg: Path, given_sha: str | None, cfg: dict) -> str:
    text = prereg.read_text()
    status = next((ln for ln in text.splitlines() if ln.startswith("Status:")), "")
    if "FROZEN" not in status or "NOT FROZEN" in status.upper():
        raise SystemExit(f"refused: {prereg.name} is not frozen ({status.strip()[:80]})")
    sha = file_sha256(prereg)
    if given_sha != sha:
        raise SystemExit("refused: --prereg-sha256 does not match the pre-registration file")
    m = re.search(r"config sha256:\s*`?([0-9a-f]{64})", text)
    if not m or m.group(1) != config_sha256(cfg):
        raise SystemExit("refused: the config hash written in the pre-registration does not match the config")
    return sha


def is_mutable_ref(ref) -> bool:
    return str(ref).strip().startswith("latest")


def snapshot_identity(manifest: dict) -> dict:
    """The snapshot id and its per-dataset content hashes. A snapshot id ends in the first 12 hex
    digits of the hash of those content hashes (pts.data.store.write_snapshot), and load_snapshot
    checks each dataset against its hash, so a matching id pins the data."""
    hashes = {n: i["content_sha256"] for n, i in sorted(manifest["datasets"].items())}
    combined = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:12]
    sid = str(manifest["snapshot_id"])
    return {"snapshot_id": sid, "dataset_sha256": hashes, "id_matches_content": sid.endswith("-" + combined)}


def event_set_sha256(events: pd.DataFrame) -> str:
    """Hash of the event set itself: two sets with equal counts but different events differ."""
    rows = sorted(
        [
            str(r.hypothesis),
            str(r.event_id),
            str(r.issuer),
            str(r.symbol),
            sorted(map(str, r.successors)),
            pd.Timestamp(r.entry).strftime("%Y-%m-%d"),
        ]
        for r in events.itertuples(index=False)
    )
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def c0_counts_from_report(rep: dict) -> dict:
    fam = rep["families"]
    return {
        "H-E1": fam["material_agreements"]["subtypes"]["core"]["mean"]["events"],
        "H-N2": fam["new_obligations"]["subtypes"]["direct_obligation_2_03"]["mean"]["events"],
    }


def load_binding_report(cfg: dict) -> tuple[dict, dict, Path]:
    """The C-0 eligible-power report named in the config, never the newest file on disk. Refuses
    a missing or modified report, one built on other snapshots, or one with other counts."""
    b = cfg.get("binding") or {}
    rel, want = b.get("c0_report"), b.get("c0_report_sha256")
    if not rel or not want:
        raise SystemExit("refused: the config names no binding C-0 report and SHA-256")
    p = ROOT / rel
    if not p.is_file():
        raise SystemExit(f"refused: binding C-0 report missing: {rel}")
    got = file_sha256(p)
    if got != want:
        raise SystemExit(
            f"refused: binding C-0 report {rel} was modified (sha256 {got[:12]}, config {want[:12]})"
        )
    rep = json.loads(p.read_text())
    snaps, problems = cfg["snapshots"], []
    if rep.get("facts_snapshot") != snaps["filings"]:
        problems.append(f"report facts snapshot {rep.get('facts_snapshot')} != config {snaps['filings']}")
    panel = (rep.get("base") or {}).get("price_panel")
    if panel != snaps["prices"]:
        problems.append(f"report price panel {panel} != config {snaps['prices']}")
    n = c0_counts_from_report(rep)
    if n != b.get("expected_events"):
        problems.append(f"report counts {n} != expected {b.get('expected_events')}")
    if problems:
        raise SystemExit("refused: binding C-0 report inconsistent: " + "; ".join(problems))
    return rep, n, p


def preflight(events, px, bench, cfg: dict, meta: dict, *, require_bound: bool) -> dict:
    """Input checks that read no return. ``problems`` stop a real run (and make inputs exit
    non-zero); ``pending`` lists bindings not yet filled in before freezing. Missing exit prices
    are not checked here: Amendment 7 values them by the registered outcome rules."""
    b = cfg.get("binding") or {}
    problems, pending = [], []
    n = {h: int((events["hypothesis"] == h).sum()) for h in HYPS}
    if n != b.get("expected_events"):
        problems.append(f"event counts {n} != frozen C-0 counts {b.get('expected_events')}")
    if set(events["hypothesis"]) - set(HYPS):
        problems.append(f"unknown hypotheses {sorted(set(events['hypothesis']) - set(HYPS))}")
    if events.duplicated(["hypothesis", "event_id"]).any():
        problems.append("duplicate event ids within a hypothesis")
    es = event_set_sha256(events)
    want = b.get("event_set_sha256")
    if not want:
        (problems if require_bound else pending).append("event_set_sha256 not bound in the config")
    elif es != want:
        problems.append(f"event set {es[:12]} != frozen {str(want)[:12]}")
    entries = pd.to_datetime(events["entry"])
    if len(entries) and (entries.min() < pd.Timestamp("2017-01-01") or entries.max() > DISCOVERY_END):
        problems.append(f"entries {entries.min().date()}..{entries.max().date()} outside 2017-2021")
    try:
        guard_discovery(px, bench)
    except RuntimeError as exc:
        problems.append(str(exc))
    bad = []
    for r in events.itertuples(index=False):
        known = r.entry in px.open.index and r.symbol in px.open.columns
        v = px.open.at[r.entry, r.symbol] if known else np.nan
        if not (np.isfinite(v) and v > 0):
            bad.append(f"{r.hypothesis}:{r.event_id}")
    if bad:
        problems.append(f"{len(bad)} events without a finite positive entry open, e.g. {bad[:5]}")
    if len(entries):
        bi = bench.close.index
        span = bi[(bi >= entries.min()) & (bi <= px.close.index.max())]
        o = bench.open.iloc[:, 0].reindex(span)
        c = bench.close.iloc[:, 0].reindex(span)
        miss = int((~(np.isfinite(o) & (o > 0) & np.isfinite(c) & (c > 0))).sum())
        if miss:
            problems.append(f"SPY open or close missing on {miss} sessions from the first entry to the end")
    for k, ref in cfg["snapshots"].items():
        ident = (meta.get("snapshot_identity") or {}).get(k)
        if is_mutable_ref(ref):
            (problems if require_bound else pending).append(f"snapshot {k} is a mutable alias ({ref})")
        if ident is None:
            problems.append(f"snapshot {k}: no identity recorded")
            continue
        if not is_mutable_ref(ref) and ident["snapshot_id"] != ref:
            problems.append(f"snapshot {k}: loaded {ident['snapshot_id']} != config {ref}")
        if not ident["id_matches_content"]:
            problems.append(f"snapshot {k}: id {ident['snapshot_id']} does not match its content hashes")
    for key, rel in (
        ("price_corrections_sha256", cfg.get("price_corrections_file")),
        ("delisting_sec_resolution_sha256", cfg.get("delisting_sec_resolution")),
    ):
        p = ROOT / rel if rel else None
        got = file_sha256(p) if p and p.is_file() else None
        if not b.get(key):
            (problems if require_bound else pending).append(f"{key} not bound in the config")
        elif got != b[key]:
            problems.append(f"{rel}: sha256 {str(got)[:12]} != config {b[key][:12]}")
    applied = sorted(c["symbol"] for c in meta.get("price_corrections_applied", []))
    if applied != sorted(b.get("required_price_corrections", [])):
        need = b.get("required_price_corrections")
        problems.append(f"price corrections applied {applied} != required {need}")
    return {
        "ok": not problems,
        "problems": problems,
        "pending": pending,
        "event_set_sha256": es,
        "events": n,
        "note": "reads prices at entry only; no abnormal return, mean or test statistic computed",
    }


def check_prior_attempts(trials: list[dict], repeat_of: str | None) -> None:
    """One predictive look per pre-registration. A completed attempt blocks any further run. An
    attempt with no outcome row, or a failed one, may have read returns: a new run needs
    --repeat-after-failed-attempt naming it, and the ledger records the repeat."""
    attempts = [t for t in trials if all(t.get(k) == v for k, v in ATTEMPT.items())]
    outcome = {t.get("attempt"): t.get("status") for t in trials if t.get("hypothesis") == OUTCOME}
    done = [t["trial_id"] for t in attempts if outcome.get(t["trial_id"]) == "completed"]
    if done:
        raise SystemExit(
            f"refused: C-1 already completed ({done[0]}); a further look needs a new pre-registration"
        )
    unfinished = [t["trial_id"] for t in attempts if outcome.get(t["trial_id"]) != "completed"]
    if repeat_of is None and unfinished:
        raise SystemExit(
            f"refused: earlier attempt {unfinished[-1]} did not complete and may have read returns; "
            f"to run again pass --repeat-after-failed-attempt {unfinished[-1]} (recorded in the ledger)"
        )
    if repeat_of is not None and repeat_of not in unfinished:
        raise SystemExit(f"refused: {repeat_of} is not an unfinished C-1 attempt in the ledger")


# ------------------------------------------------------------------------- the pipeline


def market_model_ar(valued: pd.DataFrame, px: c1.Prices, bench: c1.Prices, cfg: dict) -> pd.Series:
    """Robustness 7(c): AR = r - beta x r_SPY, beta from daily closes over 252 sessions ending
    30 sessions before entry (needs pre-2017 history; NaN when too short)."""
    est, gap = cfg["market_model"]["estimation_sessions"], cfg["market_model"]["gap_sessions"]
    idx = px.close.index
    pos = {d: i for i, d in enumerate(idx)}
    rb = bench.close.iloc[:, 0].pct_change()
    out = {}
    for v in valued.itertuples(index=False):
        hi = pos[v.entry] - gap
        lo = hi - est
        if lo < 1:
            out[v.event_id] = np.nan
            continue
        rs = px.close[v.symbol].iloc[lo:hi].pct_change()
        df = pd.concat([rs, rb.iloc[lo:hi]], axis=1).dropna()
        if len(df) < 120:
            out[v.event_id] = np.nan
            continue
        beta = float(np.cov(df.iloc[:, 0], df.iloc[:, 1])[0, 1] / df.iloc[:, 1].var())
        out[v.event_id] = v.stock_return - beta * v.bench_return
    return valued["event_id"].map(out)


def describe(g: pd.DataFrame, col: str = "ar") -> dict:
    y = g[col].dropna().to_numpy(float)
    if len(y) == 0:
        return {"n": 0}
    pos_ = int((y > 0).sum())
    t2 = c1.clustered_t(g.dropna(subset=[col]).assign(ar=g[col])) if len(y) > 2 else None
    return {
        "n": len(y),
        "mean": float(y.mean()),
        "median": float(np.median(y)),
        "share_positive": pos_ / len(y),
        "sign_test_p": float(stats.binomtest(pos_, len(y)).pvalue),
        "two_way_t": t2["two_way"]["t"] if t2 else None,
        "two_way_p": t2["two_way"]["p_two_sided"] if t2 else None,
    }


def first_per_issuer(g: pd.DataFrame, sessions: pd.DatetimeIndex, window: int) -> pd.DataFrame:
    pos = {d: i for i, d in enumerate(sessions)}
    keep, last = [], {}
    for r in g.sort_values("entry").itertuples():
        i = pos[r.entry]
        if r.issuer in last and i - last[r.issuer] < window:
            continue
        last[r.issuer] = i
        keep.append(r.Index)
    return g.loc[keep]


def robustness(valued: pd.DataFrame, px, bench, events, delist_by_scen: dict, cfg: dict) -> dict:
    out = {}
    w = cfg["window_sessions"]
    for h in HYPS:
        g = valued[valued["hypothesis"] == h]
        r: dict = {}
        covid = g["entry"].between("2020-03-01", "2020-04-30")
        r["a_excluding_mar_apr_2020"] = describe(g[~covid])
        lo, hi = g["ar"].quantile([0.01, 0.99])
        r["b_winsorized_1_99"] = describe(g.assign(ar=g["ar"].clip(lo, hi)))
        r["c_market_model"] = describe(g.assign(ar=g["ar_market_model"]))
        r["d_median_and_sign"] = {k: describe(g)[k] for k in ("median", "share_positive", "sign_test_p")}
        r["e_first_event_per_issuer_per_window"] = describe(first_per_issuer(g, px.close.index, w))
        r["f_exit_bar_only"] = describe(g[g["exit_class"] == "exit_bar"])
        r["f_without_stopped_trading"] = describe(g[g["exit_class"] != "stopped_trading"])
        e_h = events[events["hypothesis"] == h]
        for scen, dmap in delist_by_scen.items():
            v2 = c1.value_events(e_h, px, bench, dmap, window=w, late=cfg["late_exit_sessions"])
            r[f"g_delisting_{scen}"] = describe(v2)
        r["h_by_year"] = {str(y): describe(gy) for y, gy in g.groupby(g["entry"].dt.year)}
        late_syms = set(g.loc[g["exit_class"] == "late_exit_gap", "symbol"])
        dmap = {k: v for k, v in delist_by_scen.get("primary", {}).items() if k not in late_syms}
        v_i = c1.value_events(e_h, px, bench, dmap, window=w, late=0)
        r["i_late_exit_rule_off"] = describe(v_i)
        out[h] = r
    return out


def missing_exit_sensitivity(valued: pd.DataFrame) -> dict:
    out = {}
    for h in HYPS:
        g = valued[valued["hypothesis"] == h]
        n = len(g)
        counts = g["exit_class"].value_counts().to_dict()
        k_approx = int(counts.get("stopped_trading", 0) + counts.get("ticker_change_followed", 0))
        out[h] = {
            "exit_classes": counts,
            "events_valued_by_approximation": k_approx,
            "bound_on_mean_shift_if_each_off_by_30pct": 0.30 * k_approx / n if n else None,
            "bound_on_mean_shift_if_each_off_by_100pct": 1.00 * k_approx / n if n else None,
            "note": "stock-for-stock targets are valued at the last close and the proceeds earn "
            "SPY; the error is the acquirer's abnormal return over the rest of the window, which "
            "need not have mean zero given a merger (valuation approximation, not a null result)",
        }
    return out


def factor_sensitivity(daily: pd.Series, factors: pd.DataFrame | None) -> dict | None:
    if factors is None:
        return None
    cols = [c for c in ("mkt_rf", "smb", "hml", "rmw", "cma", "mom") if c in factors]
    f = factors.reindex(daily.index).dropna()
    if len(f) < 120:
        return None
    try:
        r = ev.factor_alpha(daily.reindex(f.index), f[cols])
    except (ValueError, np.linalg.LinAlgError):
        return None
    return {k: r[k] for k in ("alpha", "alpha_t", "alpha_ann", "betas", "beta_t", "r2", "n")}


def run_pipeline(
    events: pd.DataFrame,
    px: c1.Prices,
    bench: c1.Prices,
    delist_by_scen: dict[str, dict[str, float]],
    cfg: dict,
    *,
    factors: pd.DataFrame | None = None,
    draws: int | None = None,
) -> dict:
    guard_discovery(px, bench)
    inf = cfg["inference"]
    w, late = cfg["window_sessions"], cfg["late_exit_sessions"]
    t0 = time.time()
    n_draws = draws or inf["bootstrap_draws"]
    effective = {
        "bootstrap_draws": n_draws,
        "block_months": inf["block_months"],
        "seed": inf["seed"],
        "alpha": inf["alpha"],
        "economic_margin": inf["economic_margin"],
        "nw_lag_months": inf["nw_lag_months"],
        "window_sessions": w,
        "late_exit_sessions": late,
        "costs": dict(cfg["costs"]),
    }
    valued = c1.value_events(events, px, bench, delist_by_scen["primary"], window=w, late=late)
    valued["ar_market_model"] = market_model_ar(valued, px, bench, cfg).to_numpy()
    months = pd.period_range("2017-01", "2021-12", freq="M")
    boot = c1.joint_maxt(
        valued[["hypothesis", "month", "issuer", "ar"]],
        months=months,
        block_months=inf["block_months"],
        draws=n_draws,
        seed=inf["seed"],
        margin=inf["economic_margin"],
        alpha=inf["alpha"],
    )
    tw = c1.two_way_maxt(valued, alpha=inf["alpha"])
    decision = c1.decide(boot, tw, alpha=inf["alpha"], margin=inf["economic_margin"])
    clustered = {h: c1.clustered_t(valued[valued["hypothesis"] == h]) for h in HYPS}

    paths = c1.position_paths(valued, px, bench, events)
    k = cfg["costs"]
    base_costs = c1.Costs(
        stock_half_spread=k["stock_half_spread"],
        impact_coef=k["impact_coef"],
        spy_side=k["spy_side"],
        borrow_annual=k["borrow_annual"],
        notional=k["notional"],
    )
    portfolio = {}
    for h in HYPS:
        ph = paths[paths["hypothesis"] == h]
        vh = valued[valued["hypothesis"] == h]
        side = c1.side_costs(vh, px, base_costs)
        res = {
            d: c1.calendar_portfolio(ph, side, d, base_costs, nw_lag=inf["nw_lag_months"])
            for d in c1.DIRECTIONS
        }
        for flat in k["stress_flat_stock_side"]:
            cs = c1.Costs(**{**base_costs.__dict__, "flat_stock_side": flat})
            s_side = c1.side_costs(vh, px, cs)
            for d in c1.DIRECTIONS:
                res[f"{d}_stress_{int(flat * 1e4)}bps"] = c1.calendar_portfolio(
                    ph, s_side, d, cs, nw_lag=inf["nw_lag_months"]
                )
        res["direction_selected_in_sample"] = c1.direction_selected_diagnostic(
            boot.estimate[h], res["long_event"], res["short_event"]
        )
        daily = ph.groupby("session")["hedged"].mean()
        daily.index = pd.to_datetime(daily.index)
        res["factor_sensitivity_long_event_gross"] = factor_sensitivity(daily, factors)
        res["spy_beta_long_event_gross"] = float(
            np.polyfit(bench.close.iloc[:, 0].pct_change().reindex(daily.index).fillna(0), daily, 1)[0]
        )
        portfolio[h] = res

    he1 = valued[valued["hypothesis"] == "H-E1"]
    hn2 = valued[valued["hypothesis"] == "H-N2"]
    dependence = {
        "issuers_in_both": len(set(he1["issuer"]) & set(hn2["issuer"])),
        "two_way_correlation_of_means": tw["correlation"],
        "issuer_to_month_se_ratio": {
            h: clustered[h]["issuer"]["se"] / clustered[h]["month"]["se"]
            for h in HYPS
            if clustered[h]["month"]["se"] > 0
        },
        "bootstrap_t_star_sd": boot.t_star_sd,
    }
    rep = {
        "schema_version": SCHEMA_VERSION,
        "effective_parameters": effective,
        "events": {h: int((valued["hypothesis"] == h).sum()) for h in HYPS},
        "per_hypothesis": {h: describe(valued[valued["hypothesis"] == h]) for h in HYPS},
        "inference": {
            "bootstrap_maxt": boot.as_dict(),
            "two_way_maxt": tw,
            "clustered_t": clustered,
            "decision": decision,
            "decision_rule": "established only if the bootstrap max-t and the two-way clustered "
            "max-t both give adjusted p < 0.05 with the same sign (pre-registration section 5)",
        },
        "portfolio": portfolio,
        "evidence_levels_note": "level 1 statistical effect; level 2 economic magnitude and "
        "historical feasibility; level 3 (independent executable profitability) can only come "
        "from a prospective or out-of-sample record and is never awarded by this run",
        "robustness": robustness(valued, px, bench, events, delist_by_scen, cfg),
        "missing_exit_sensitivity": missing_exit_sensitivity(valued),
        "dependence": dependence,
        "exploratory": {
            "note": "63-session horizon and all-events material agreements mean are outside this "
            "run's formal family; reported elsewhere and labelled exploratory"
        },
        "runtime_seconds": round(time.time() - t0, 1),
    }
    return json.loads(json.dumps(rep, default=_json_default))


def _json_default(o):
    if isinstance(o, (pd.Timestamp, pd.Period)):
        return str(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, tuple):
        return list(o)
    return str(o)


# ------------------------------------------------------------------------- synthetic


def synthetic_inputs(seed: int = 7, effects=(0.01, 0.0), n_symbols: int = 80) -> tuple:
    """A generated panel 2016-2021 with planted mean abnormal returns, repeated issuers,
    overlapping holds, one merger stop, one suspension, one ticker change and SPY."""
    rng = np.random.default_rng(seed)
    sess = pd.bdate_range("2016-01-04", "2021-12-31")
    T = len(sess)
    mkt = 0.0003 + 0.01 * rng.standard_normal(T)
    spy_close = 300 * np.cumprod(1 + mkt)  # simple returns, so no compounding drift between legs
    spy_open = spy_close / (1 + mkt) * (1 + 0.002 * rng.standard_normal(T))
    syms = [f"S{i:02d}" for i in range(n_symbols)]
    beta = 0.7 + 0.6 * rng.random(n_symbols)
    rets = beta[None, :] * mkt[:, None] + 0.015 * rng.standard_normal((T, n_symbols))
    beta_mean_one = beta - beta.mean() + 1.0
    rets = rets + (beta_mean_one - beta)[None, :] * mkt[:, None]
    events, bumps = [], np.zeros((T, n_symbols))
    start = sess.get_loc(pd.Timestamp("2017-01-03"))
    last_entry = sess.get_loc(pd.Timestamp("2021-11-26"))
    k = 0
    for h, eff, n in (("H-E1", effects[0], 400), ("H-N2", effects[1], 600)):
        for _ in range(n):
            j = int(rng.integers(0, n_symbols // 2 if h == "H-E1" else n_symbols))  # repeated issuers
            i0 = int(rng.integers(start, last_entry))
            bumps[i0 : i0 + 21, j] += eff / 21
            events.append(
                {
                    "event_id": f"x{k}",
                    "hypothesis": h,
                    "issuer": f"C{j}",
                    "symbol": syms[j],
                    "successors": [],
                    "entry": sess[i0],
                }
            )
            k += 1
    rets = rets + bumps
    close = 50 * np.cumprod(1 + rets, axis=0)
    open_ = close / (1 + rets) * (1 + 0.003 * rng.standard_normal((T, n_symbols)))
    C = pd.DataFrame(close, index=sess, columns=syms)
    OP = pd.DataFrame(open_, index=sess, columns=syms)
    V = pd.DataFrame(2e6, index=sess, columns=syms)
    ev_df = pd.DataFrame(events)
    # special cases on three events of H-E1
    e0, e1, e2 = ev_df.index[ev_df["hypothesis"] == "H-E1"][:3]
    i = sess.get_loc(ev_df.at[e0, "entry"])
    ev_df.at[e0, "symbol"] = "MRG"
    C["MRG"], OP["MRG"], V["MRG"] = C["S00"], OP["S00"], 2e6
    C.loc[sess[i + 6] :, "MRG"] = np.nan
    OP.loc[sess[i + 6] :, "MRG"] = np.nan
    i = sess.get_loc(ev_df.at[e1, "entry"])
    ev_df.at[e1, "symbol"] = "SUS"
    C["SUS"], OP["SUS"], V["SUS"] = C["S01"], OP["S01"], 2e6
    C.iloc[i + 19 : i + 23, C.columns.get_loc("SUS")] = np.nan
    i = sess.get_loc(ev_df.at[e2, "entry"])
    ev_df.at[e2, "symbol"], ev_df.at[e2, "successors"] = "OLD", ["NEW"]
    C["OLD"], OP["OLD"], V["OLD"] = C["S02"], OP["S02"], 2e6
    C["NEW"], OP["NEW"], V["NEW"] = C["S02"] / 2, OP["S02"] / 2, 4e6
    C.loc[sess[i + 8] :, "OLD"] = np.nan
    OP.loc[sess[i + 8] :, "OLD"] = np.nan
    C.loc[: sess[i + 7], "NEW"] = np.nan
    px = c1.Prices(open=OP, close=C, volume=V)
    bench = c1.Prices(
        open=pd.DataFrame({"SPY": spy_open}, index=sess), close=pd.DataFrame({"SPY": spy_close}, index=sess)
    )
    scen = {"primary": {"MRG": 0.0}, "none": {}, "severe": {"MRG": -0.55}, "uniform_minus30": {"MRG": -0.30}}
    # the planted mean actually inside each window, counting same-issuer events that overlap
    truth = {}
    for h in ("H-E1", "H-N2"):
        g = ev_df[(ev_df["hypothesis"] == h) & ev_df["symbol"].str.fullmatch(r"S\d+")]
        vals = [
            bumps[sess.get_loc(r.entry) : sess.get_loc(r.entry) + 21, int(r.symbol[1:])].sum()
            for r in g.itertuples()
        ]
        truth[h] = float(np.mean(vals))
    ev_df.attrs["planted_mean_in_windows"] = truth
    return ev_df, px, bench, scen


# ------------------------------------------------------------------------- real inputs


def sec_cash_returns(
    endings: pd.DataFrame, res_rows: list[dict], base: dict, max_days: int = 5
) -> tuple[dict, dict]:
    """Sensitivity scenario: value a stopped symbol at the unique cash price that the S2-0 SEC
    resolution found, but only when that resolution describes the same ending. The resolution was
    made on the full 2016-2026 panel, so a symbol can carry a later deal (Arconic's 2023 buy-out,
    Bio-Techne's 2026 one) while its bars in the discovery panel end earlier for another reason
    (a rename, a cut at 2021). A resolution is used only if its last session is within
    ``max_days`` calendar days of the ending's last session (readiness check, 2026-12-18)."""
    out, used = dict(base), {}
    res = {r["symbol"]: r for r in res_rows}
    for e in endings.itertuples(index=False):
        r = res.get(e.symbol)
        if not (r and r.get("cash_unique") and r.get("cash_per_share") and not r.get("stock_component")):
            continue
        gap = abs((pd.Timestamp(r["last_session"]) - pd.Timestamp(e.last_session)).days)
        if gap > max_days:
            continue
        out[e.symbol] = float(r["cash_per_share"]) / float(e.last_close) - 1.0
        used[e.symbol] = out[e.symbol]
    return out, used


def real_inputs(cfg: dict) -> tuple:
    """Events, prices cut at the end of discovery, SPY, delisting maps and factors."""
    import c0_eligible_power as ep
    import c0_event_feasibility as c0

    from pts.data import corrections, delisting, edgar
    from pts.data.checks import expected_sessions
    from pts.data.panel import drop_reused_segments
    from pts.data.store import load_snapshot, pivot_field, resolve_snapshot

    ctx = c0.load_context(cfg["snapshots"]["filings"])
    ident = {"filings": snapshot_identity(ctx["fman"])}
    sessions = expected_sessions(c0.HISTORY_START, pd.Timestamp("2022-03-31"))
    closes = edgar.session_close_hours(sessions)
    evs, _f, _s, _r = c0.load_8k(ctx)
    orig = evs[~evs["is_amendment"]].copy()
    f, _ = ep.eligible_frame(orig, sessions, closes)
    pman, pdata = load_snapshot(resolve_snapshot(cfg["snapshots"]["prices"]))
    ident["prices"] = snapshot_identity(pman)
    bars = pdata["bars"].copy()
    bars["session"] = pd.to_datetime(bars["session"]).dt.normalize()
    bars = bars[bars["session"] <= DISCOVERY_END]  # nothing from 2022-2026 goes further
    have = ep.bar_index(bars, ctx["cmap"], sessions)
    f = ep.entry_and_exit(f, ctx["cmap"], have, sessions)
    spells = ctx["cmap"][["symbol", "start", "end"]].drop_duplicates()
    bars = bars[np.isfinite(bars["close"]) & (bars["close"] > 0)]
    hist = sessions[sessions <= DISCOVERY_END]
    bars, _ = drop_reused_segments(bars, spells, hist, ep.GAP_SESSIONS)
    for sym, first_valid in ep.IDENTITY_SWAPS:
        bars = bars[~((bars["symbol"] == sym) & (bars["session"] < first_valid))]
    OP = pivot_field(bars, "open").reindex(hist)
    C = pivot_field(bars, "close").reindex(hist)
    V = pivot_field(bars, "volume").reindex(hist)
    fixes = corrections.load_price_corrections(ROOT / cfg["price_corrections_file"])
    C, applied = corrections.apply_price_corrections(C, fixes)
    OP, _ = corrections.apply_price_corrections(OP, fixes)
    px = c1.Prices(open=OP, close=C, volume=V)

    bman, bdata = load_snapshot(resolve_snapshot(cfg["snapshots"]["benchmarks"]))
    ident["benchmarks"] = snapshot_identity(bman)
    sb = bdata["bars"][bdata["bars"]["symbol"] == "SPY"].copy()
    sb["session"] = pd.to_datetime(sb["session"]).dt.normalize()
    sb = sb[sb["session"] <= DISCOVERY_END].set_index("session").reindex(hist)
    bench = c1.Prices(
        open=sb[["open"]].rename(columns={"open": "SPY"}),
        close=sb[["close"]].rename(columns={"close": "SPY"}),
    )
    factors = None
    if "factors5" in bdata:
        fac = bdata["factors5"].copy()
        fac["session"] = pd.to_datetime(fac["session"])
        fac = fac[fac["session"] <= DISCOVERY_END].set_index("session")
        if "momentum_factor" in bdata:
            mom = bdata["momentum_factor"].copy()
            mom["session"] = pd.to_datetime(mom["session"])
            fac = fac.join(mom.set_index("session")[["mom"]], how="inner")
        factors = fac

    m = ctx["cmap"][["symbol", "start", "end", "cik"]].copy()
    m["cik"] = m["cik"].astype("int64")
    by_cik = {c: g for c, g in m.groupby("cik")}
    rows, steps = [], {}
    for h, spec in cfg["hypotheses"].items():
        fam, table = (
            ("material_agreement", ep.MA_SUBTYPES)
            if spec["family"] == "material_agreements"
            else ("new_obligation", ep.NO_SUBTYPES)
        )
        whole = f[f[fam]].copy()
        whole["subtype"] = [ep.subtype(x, table) for x in whole["items"]]
        sample = ep.final_mean_sample(f, f[fam], table, spec["subtype"])
        steps[h] = {"filters_whole_family": ep._steps(whole)[0], "final_events": len(sample)}
        for r in sample.itertuples(index=False):
            cg = by_cik[int(r.cik)]
            cover = cg[(cg["start"] <= r.filing_date) & (cg["end"].isna() | (r.filing_date <= cg["end"]))]
            day = pd.Timestamp(r.exec).normalize()
            entering = [s for s in sorted(set(cover["symbol"])) if (s, day) in have]
            rows.append(
                {
                    "event_id": r.accession,
                    "hypothesis": h,
                    "issuer": int(r.cik),
                    "symbol": entering[0],
                    "successors": sorted(set(cg["symbol"]) - set(entering)),
                    "entry": day,
                }
            )
    events = pd.DataFrame(rows)
    endings = delisting.classify_endings(C, spells, pdata.get("holdings"))
    scen = {"primary": delisting.scenario_returns(endings, cfg["delisting_scenario_primary"])}
    for s in cfg["delisting_scenarios_sensitivity"]:
        scen[s] = delisting.scenario_returns(endings, s)
    # Sensitivity only: where the S2-0 SEC resolution found a unique cash price for a symbol
    # that stopped trading, value it at that price (a different panel snapshot, so never primary).
    res_file = ROOT / cfg.get("delisting_sec_resolution", "")
    res_rows = json.loads(res_file.read_text())["rows"] if res_file.is_file() else []
    sec_cash, sec_used = sec_cash_returns(endings, res_rows, scen["primary"])
    scen["sec_cash_where_known"] = sec_cash
    meta = {
        "filings_snapshot": ctx["fman"]["snapshot_id"],
        "prices_snapshot": pman["snapshot_id"],
        "benchmarks_snapshot": bman["snapshot_id"],
        "snapshot_identity": ident,
        "artifact_sha256": {
            "price_corrections_file": file_sha256(ROOT / cfg["price_corrections_file"]),
            "delisting_sec_resolution": file_sha256(res_file) if res_file.is_file() else None,
        },
        "sample_steps": steps,
        "ending_classes": endings.set_index("symbol")["cls"].to_dict(),
        "sec_cash_resolutions_used": sec_used,
        "price_corrections_applied": applied,
    }
    return events, px, bench, scen, factors, meta


# ------------------------------------------------------------------------- inputs check


def inputs_check(events, px, bench, scen, factors, c0_counts: dict) -> dict:
    """Event and panel checks that read no return: counts, dates, symbol coverage at entry."""
    guard_discovery(px, bench)
    n = {h: int((events["hypothesis"] == h).sum()) for h in HYPS}
    entry_open_ok = {
        h: int(
            sum(
                pd.notna(px.open.at[r.entry, r.symbol])
                for r in events[events["hypothesis"] == h].itertuples()
            )
        )
        for h in HYPS
    }
    return {
        "events": n,
        "c0_counts": c0_counts,
        "matches_c0_counts": n == c0_counts,
        "entries_with_an_open_price": entry_open_ok,
        "issuers": {h: int(events.loc[events["hypothesis"] == h, "issuer"].nunique()) for h in HYPS},
        "entry_range": [str(events["entry"].min().date()), str(events["entry"].max().date())],
        "events_with_successor_symbols": int(events["successors"].map(len).gt(0).sum()),
        "price_panel_last_session": str(px.close.index.max().date()),
        "spy_sessions": int(bench.close.iloc[:, 0].notna().sum()),
        "factor_sessions": None if factors is None else len(factors),
        "stopped_symbol_classes": {k: len(v) for k, v in scen.items()},
        "note": "no abnormal return, mean or test statistic computed",
    }


# ------------------------------------------------------------------------- plan


def plan(cfg: dict) -> dict:
    rep, n, p = load_binding_report(cfg)
    out = {
        "source": str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else p.name,
        "source_sha256": cfg["binding"]["c0_report_sha256"],
        "price_panel": rep["base"].get("price_panel"),
        "events": n,
        "overlap": rep.get("c1_family_overlap"),
        "power_planning_sigma_with_allowance": {h: c1.analytical_power(v) for h, v in n.items()},
        "power_base_sigma_no_allowance": {h: c1.analytical_power(v, allowance=1.0) for h, v in n.items()},
        "note": "normal approximation, Bonferroni over two (conservative stand-in for max-t); no "
        "price or return read",
    }
    return out


# ------------------------------------------------------------------------- real run


def run_real(cfg: dict, prereg_sha_given: str | None, repeat_of: str | None = None) -> tuple[dict, Path]:
    """Every check that can refuse runs before the first return is computed."""
    git = ledger.git_info(ROOT)
    if git.get("dirty") or git.get("commit") in (None, "", "unknown"):
        raise SystemExit(
            f"refused: the git tree must be a clean commit (dirty files: {git.get('dirty_files')})"
        )
    sha = check_real_run_allowed(ROOT / cfg["prereg_file"], prereg_sha_given, cfg)
    mutable = {k: v for k, v in cfg["snapshots"].items() if is_mutable_ref(v)}
    if mutable:
        raise SystemExit(f"refused: mutable snapshot aliases in a frozen run: {mutable}")
    b = cfg.get("binding") or {}
    for key in ("event_set_sha256", "price_corrections_sha256", "delisting_sec_resolution_sha256"):
        if not b.get(key):
            raise SystemExit(f"refused: binding.{key} is not set in the config")
    load_binding_report(cfg)
    check_prior_attempts(ledger.read_trials(LEDGER), repeat_of)
    path = OUT / f"c1_primary__{cfg['snapshots']['prices']}__{sha[:12]}.json"
    if path.exists():
        raise SystemExit(f"refused: {path.name} already exists; a result is never overwritten")

    events, px, bench, scen, factors, m = real_inputs(cfg)
    pf = preflight(events, px, bench, cfg, m, require_bound=True)
    if pf["problems"]:
        raise SystemExit("refused before any return was computed:\n  " + "\n  ".join(pf["problems"]))

    record = {
        **ATTEMPT,
        "status": "started",
        "prereg_sha256": sha,
        "config_sha256": config_sha256(cfg),
        "event_set_sha256": pf["event_set_sha256"],
        "snapshots": {k: m[k] for k in ("filings_snapshot", "prices_snapshot", "benchmarks_snapshot")},
        "report": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "repeat_of": repeat_of,
        "git": git,
    }
    attempt = ledger.append_trial(record, path=LEDGER)
    try:
        res = run_pipeline(events, px, bench, scen, cfg, factors=factors)
        eff, inf = res["effective_parameters"], cfg["inference"]
        if eff["bootstrap_draws"] != inf["bootstrap_draws"] or eff["seed"] != inf["seed"]:
            raise RuntimeError("effective parameters differ from the frozen config")
        rep = {
            "experiment": "c1_primary",
            "mode": "real",
            "attempt_trial_id": attempt["trial_id"],
            "prereg_sha256": sha,
            "config_sha256": config_sha256(cfg),
            "git": git,
            "binding": b,
            "preflight": pf,
            **m,
            **res,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as fh:
            fh.write(json.dumps(rep, indent=1, default=_json_default))
    except BaseException as exc:
        ledger.append_trial(
            {
                "hypothesis": OUTCOME,
                "attempt": attempt["trial_id"],
                "status": "failed",
                "error": f"{type(exc).__name__}: {str(exc)[:300]}",
            },
            path=LEDGER,
        )
        raise
    ledger.append_trial(
        {
            "hypothesis": OUTCOME,
            "attempt": attempt["trial_id"],
            "status": "completed",
            "report": record["report"],
            "report_sha256": file_sha256(path),
            "decision": rep["inference"]["decision"],
        },
        path=LEDGER,
    )
    return rep, path


# ------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "synthetic", "inputs", "real"])
    ap.add_argument("--config", default=None, help="config file (not in real mode)")
    ap.add_argument("--draws", type=int, default=None, help="bootstrap draws, synthetic only")
    ap.add_argument("--seed", type=int, default=None, help="synthetic panel seed (default 7)")
    ap.add_argument("--prereg-sha256", default=None)
    ap.add_argument("--repeat-after-failed-attempt", default=None, help="real mode only")
    ap.add_argument("--out", default=None, help="output folder (not in real mode)")
    a = ap.parse_args(argv)
    if a.mode == "real":
        given = [f"--{n}" for n in REAL_FORBIDDEN_ARGS if getattr(a, n) is not None]
        if given:
            raise SystemExit(
                f"refused: {', '.join(given)} cannot be used in real mode; the frozen config fixes "
                "every parameter and the output path"
            )
    else:
        if a.repeat_after_failed_attempt is not None:
            raise SystemExit("refused: --repeat-after-failed-attempt is for real mode only")
        if a.draws is not None and a.mode != "synthetic":
            raise SystemExit("refused: --draws is for synthetic mode only")
    cfg = load_config(Path(a.config) if a.config else CONFIG)
    out = Path(a.out) if a.out else OUT
    seed = 7 if a.seed is None else a.seed
    meta = {
        "experiment": "c1_primary",
        "mode": a.mode,
        "config_sha256": config_sha256(cfg),
        "prereg_sha256_now": file_sha256(ROOT / cfg["prereg_file"]),
        "git": ledger.git_info(ROOT),
    }
    status = 0
    if a.mode == "real":
        rep, path = run_real(cfg, a.prereg_sha256, a.repeat_after_failed_attempt)
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    else:
        if a.mode == "plan":
            rep = {**meta, **plan(cfg)}
            path = out / "plan.json"
        elif a.mode == "synthetic":
            events, px, bench, scen = synthetic_inputs(seed)
            rep = {
                **meta,
                "synthetic_seed": seed,
                "planted_per_event": {"H-E1": 0.01, "H-N2": 0.0},
                "planted_mean_in_windows": events.attrs["planted_mean_in_windows"],
            }
            rep.update(run_pipeline(events, px, bench, scen, cfg, draws=a.draws or 2000))
            path = out / "synthetic" / f"c1_primary__synthetic__seed{seed}.json"
        else:
            c0_counts = plan(cfg)["events"]
            events, px, bench, scen, factors, m = real_inputs(cfg)
            pf = preflight(events, px, bench, cfg, m, require_bound=False)
            rep = {**meta, **m, **inputs_check(events, px, bench, scen, factors, c0_counts), "preflight": pf}
            path = out / f"inputs__{m['prices_snapshot']}.json"
            status = 0 if (rep["matches_c0_counts"] and pf["ok"]) else 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rep, indent=1, default=_json_default))
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    if a.mode == "inputs":
        show = {k: rep[k] for k in ("events", "matches_c0_counts", "stopped_symbol_classes")}
        keys = ("ok", "problems", "pending", "event_set_sha256")
        show["preflight"] = {k: rep["preflight"][k] for k in keys}
        print(json.dumps(show, indent=1))
        return status
    if a.mode == "synthetic":
        print(
            "planted mean inside windows (incl. overlapping same-issuer events):",
            rep["planted_mean_in_windows"],
        )
    if a.mode != "plan":
        for h in HYPS:
            d = rep["inference"]["decision"][h]
            b = rep["inference"]["bootstrap_maxt"]
            print(
                f"{h}: n {rep['events'][h]}, mean {b['estimate'][h]:.4f}, max-t p {b['p_maxt'][h]:.4f}, "
                f"two-way p {rep['inference']['two_way_maxt']['p_maxt'][h]:.4f} "
                f"-> {d['outcome']} ({d['evidence_level']})"
            )
    else:
        for h, p in rep["power_planning_sigma_with_allowance"].items():
            row = " ".join(f"{k}:{v['power_reject_zero']:.2f}" for k, v in p["by_true_effect"].items())
            print(f"{h}: n {p['n']}, power {row}, TOST pass at zero {p['prob_tost_pass_at_zero']:.2f}")
    return status


if __name__ == "__main__":
    sys.exit(main())
