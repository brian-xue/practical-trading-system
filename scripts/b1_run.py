"""B-1a (disclosure similarity -> returns) and B-1b (new risk-factor text -> volatility).

Pre-registrations: docs/prereg/B1A_DISCLOSURE_SIMILARITY_DRAFT.md and
docs/prereg/B1B_NEW_RISK_FACTORS_DRAFT.md (revision 3.1, FROZEN 2026-12-19). Config:
configs/experiments/b1_primary.yaml.

Modes:
  plan       analytic power and minimum detectable effects from the config's labelled
             assumptions (and the corpus counts when the corpus snapshot is present). Reads no
             price, return or volatility.
  synthetic  runs the full pipelines on synthetic worlds with planted effects (zero, positive,
             negative, a lagged feature with no incremental information); --replications N
             adds a Monte Carlo of rejection rates through the actual pipeline.
  inputs     text corpus, membership and past prices only: signal coverage, the B-1b event set,
             ex-ante eligibility (nothing after an event's origin is read), the deterministic
             signal-set and event-set hashes, and every consistency check. Exit status 1 on any
             material problem.
  real       the single historical predictive look. Refuses unless both pre-registrations are
             FROZEN, their SHA-256s are given, the config hash written in them matches, every
             snapshot is an exact id, the binding hashes are set and match the inputs, the git
             tree is clean, and no earlier B-1 attempt exists in the ledger. Takes no --config,
             --draws, --seed or --out. The ledger gets an attempt row before any outcome is read
             and an outcome row (completed or failed) after; a result file is never overwritten.

Usage:  uv run python scripts/b1_run.py plan|synthetic|inputs
        uv run python scripts/b1_run.py real --prereg-sha256-b1a <sha> --prereg-sha256-b1b <sha>
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from pts import ledger  # noqa: E402
from pts import run_guard as rg  # noqa: E402
from pts.text import b1_eval as be  # noqa: E402
from pts.text import b1_features as bf  # noqa: E402
from pts.text import b1_pipeline as bp  # noqa: E402
from pts.text import b1_synthetic as bs  # noqa: E402

CONFIG = ROOT / "configs" / "experiments" / "b1_primary.yaml"
OUT = ROOT / "reports" / "b1"
LEDGER = ROOT / "ledger" / "trials.jsonl"
ATTEMPT = {"hypothesis": "B1", "experiment": "b1_primary"}
OUTCOME = "B1-outcome"
REAL_FORBIDDEN_ARGS = ("config", "draws", "seed", "out", "replications")
# files the price panel applies (a2_run sp500 rule); their hashes are bound at the freeze
PINNED_FILES = {
    "price_corrections_sha256": "configs/data/price_corrections.yaml",
    "corporate_actions_sha256": "configs/data/corporate_actions.yaml",
}

# filing-level value column -> (rank column, forms, max age in days, sign)
SIGNALS = {
    "sim": ("sim_rank", ("10-K", "10-Q"), 183, 1),
    "sim_raw_tf": ("sim_raw_tf_rank", ("10-K", "10-Q"), 183, 1),
    "sim_tfidf": ("sim_tfidf_rank", ("10-K", "10-Q"), 183, 1),
    "full_cosine_nostop": ("full_cosine_rank", ("10-K", "10-Q"), 183, 1),
    "mdna_cosine_nostop": ("mdna_cosine_rank", ("10-K", "10-Q"), 183, 1),
    "risk_factors_cosine_nostop": ("rf_cosine_rank", ("10-K",), 400, 1),
    "sim_v2": ("sim_v2_rank", ("10-K", "10-Q"), 183, 1),
    "rf_new_share": ("rf_new_share_rank_reversed", ("10-K",), 400, -1),
}
B1B_RANKS = {
    "rf_removed_share": "rf_removed_rank",
    "rf_jaccard_distance": "rf_jaccard_distance_rank",
    "rf_new_share_no_boilerplate_removal": "rf_new_share_nobp_rank",
    "rf_new_share_v2": "rf_new_share_v2_rank",
}
SYN_PRICE = [f"p{k}" for k in range(8)]
SYN_FUND = [f"f{k}" for k in range(4)]


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (pd.Timestamp, pd.Period)):
        return str(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


# ----------------------------------------------------------------------------- shared steps


def b1a_signal_panel(feats: pd.DataFrame, dates: pd.DatetimeIndex, cfg: dict) -> pd.DataFrame:
    """All B-1a and B-1b-return signals at each formation date (cohort ranks, point in time)."""
    c = cfg["b1a"]
    out = None
    for value, (col, forms, max_age, sign) in SIGNALS.items():
        if value not in feats:
            continue
        s = bf.monthly_signal(
            feats, dates, value, forms, max_age if value != "sim" else c["max_age_days"], c["min_cohort"]
        )
        s = s.rename(
            columns={
                "signal": col,
                "accession": f"{col}_accession",
                "fresh": f"{col}_fresh",
                "age_days": f"{col}_age",
            }
        )
        s[col] = sign * s[col]
        keep = ["date", "cik", col, f"{col}_accession", f"{col}_fresh"]
        out = s[keep] if out is None else out.merge(s[keep], on=["date", "cik"], how="outer")
    out = out.rename(columns={"sim_rank_fresh": "fresh"})
    return out


def b1b_event_frame(feats: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """B-1b events (10-K Item 1A pairs) with the primary rank and the sensitivity ranks, each
    ranked within its cohort at the event's own usable session."""
    ev = bf.b1b_events(feats, "rf_new_share", cfg["b1a"]["min_cohort"])
    for value, col in B1B_RANKS.items():
        if value in feats:
            s = bf.b1b_events(feats, value, cfg["b1a"]["min_cohort"])[["accession", "x"]].rename(
                columns={"x": col}
            )
            ev = ev.merge(s, on="accession", how="left")
    fc = feats.set_index("accession")["fiscal_change"] if "fiscal_change" in feats else None
    if fc is not None:
        ev["fiscal_change"] = ev["accession"].map(fc)
    return ev


def signal_set_sha(sig: pd.DataFrame) -> str:
    return rg.frame_sha256(sig.dropna(subset=["sim_rank"]), ["date", "cik", "sim_rank_accession"])


def event_set_sha(ev: pd.DataFrame) -> str:
    return rg.frame_sha256(ev, ["cik", "accession", "origin"])


# ----------------------------------------------------------------------------- plan


def corpus_counts(cfg: dict) -> dict:
    """Counts from the corpus snapshot when it is on this machine (text only)."""
    try:
        from pts.data.store import load_snapshot, resolve_snapshot

        man, ds = load_snapshot(resolve_snapshot(cfg["snapshots"]["text_corpus"]))
    except Exception as exc:  # the corpus is built on the Mac
        return {"source": f"config assumptions (corpus snapshot not found: {type(exc).__name__})"}
    feats = ds["filing_features"]
    ev = bf.b1b_events(feats, "rf_new_share", cfg["b1a"]["min_cohort"])
    ev = ev[(ev["origin"] >= cfg["discovery"]["start"]) & (ev["origin"] <= cfg["discovery"]["end"])]
    return {
        "source": man["snapshot_id"],
        "b1b_events": len(ev) or cfg["power"]["b1b_events"],
        "b1b_events_before_membership_and_window_filters": len(ev),
    }


def plan(cfg: dict) -> dict:
    counts = corpus_counts(cfg)
    return {
        "counts": counts,
        "power": bp.power_tables(cfg, counts),
        "note": "analytic approximations; the synthetic Monte Carlo runs the actual pipeline",
    }


# ----------------------------------------------------------------------------- synthetic


def synthetic_cfg(cfg: dict) -> dict:
    c = json.loads(json.dumps(cfg))
    c["b1a"]["price_controls"], c["b1a"]["fundamental_controls"] = SYN_PRICE, SYN_FUND
    c["b1a"]["sensitivity_signals"] = {}
    c["b1b"]["sensitivity_ranks"] = {}
    c["b1b_return"]["extra_controls"] = []
    return c


def synthetic_world(seed: int, b1a_gamma: float, b1b_mode: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    f, dates = bs.b1a_filings(seed)
    sig = bf.monthly_signal(f, dates, "cosine_nostop")
    panel = bs.b1a_returns(seed, sig, b1a_gamma).merge(
        sig[["date", "cik", "signal", "fresh"]].rename(columns={"signal": "sim_rank"}),
        on=["date", "cik"],
        how="left",
    )
    panel["rf_new_share_rank_reversed"] = np.random.default_rng(seed + 9).uniform(-0.5, 0.5, len(panel))
    ff, R = bs.b1b_world(seed + 100, b1b_mode)
    ev = bf.b1b_events(ff)
    ev = ev[ev["origin"] >= "2017-01-01"]
    ev = be.vol_targets(R, ev, 63, R.index[-1])
    return panel, ev


def _mc_rep(job: tuple[int, str, float, str, int]) -> dict:
    """One Monte Carlo replication: every p the decision rule uses (no outcome of real data)."""
    rep_seed, world, g, mode, draws = job
    panel, ev = synthetic_world(rep_seed, g, mode)
    ic = be.partial_ic(panel, "sim_rank", "label", SYN_PRICE, SYN_FUND)
    el = ev[ev["eligible"].fillna(False).astype(bool)]
    reg = be.b1b_regression(el, 4)
    return {
        "seed": rep_seed,
        "world": world,
        "a": {
            "analytic": be.nw_test(ic, 3)["p"],
            "bootstrap": be.block_bootstrap_mean_p(ic, 6, draws, rep_seed)["p"],
            "cluster": be.cluster_p(bp._issuer_cluster_ic_t(panel, "sim_rank", SYN_PRICE, SYN_FUND, 30)),
        },
        "b": {
            "analytic": reg["p"],
            "bootstrap": be.b1b_bootstrap(el, 6, draws, rep_seed)["p"],
            "cluster": be.cluster_p(reg.get("t_issuer")),
        },
    }


def monte_carlo(seed: int, draws: int, replications: int, workers: int | None = None) -> dict:
    """Size and power of three versions of the primary rule over ``replications`` synthetic worlds:
    the analytic test alone, analytic AND bootstrap (draft rev 2), and analytic AND bootstrap AND
    issuer-clustered (draft rev 3). Family-wise rate: Holm at 0.05 over {B-1a, B-1b}."""
    from concurrent.futures import ProcessPoolExecutor

    jobs = [
        (seed + 1000 + i, w, g, m, draws)
        for i in range(replications)
        for w, g, m in (("null", 0.0, "zero"), ("positive", 0.01, "positive"))
    ]
    workers = workers or min(4, os.cpu_count() or 1)
    if workers == 1:
        reps = [_mc_rep(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            reps = list(ex.map(_mc_rep, jobs, chunksize=4))
    rules = {
        "analytic_only": ("analytic",),
        "analytic_and_bootstrap_rev2": ("analytic", "bootstrap"),
        "analytic_bootstrap_cluster_rev3": ("analytic", "bootstrap", "cluster"),
    }

    def passes(ps: dict, hyp: str, keys: tuple) -> bool:
        # Holm over the pair, applied to each kind of p separately, as in decide()
        for k in keys:
            adj = be.holm({h: ps[h][k] for h in ("a", "b") if ps[h][k] is not None})
            if adj.get(hyp) is None or adj[hyp] >= 0.05:
                return False
        return True

    res: dict = {}
    for world in ("null", "positive"):
        rw = [r for r in reps if r["world"] == world]
        res[world] = {}
        for rname, keys in rules.items():
            ra = sum(passes(r, "a", keys) for r in rw)
            rb = sum(passes(r, "b", keys) for r in rw)
            fw = sum(passes(r, "a", keys) or passes(r, "b", keys) for r in rw)
            res[world][rname] = {"B-1a": ra / len(rw), "B-1b": rb / len(rw), "family_any": fw / len(rw)}
    return {
        "replications": replications,
        "draws": draws,
        "replication_seeds": [seed + 1000, seed + 1000 + replications - 1],
        "family_alpha": 0.05,
        "rejection_rate": res,
        "nominal": "family-wise 0.05 under the null; per hypothesis about 0.025-0.05 under Holm",
        "positive_world": "B-1a gamma 0.01; B-1b positive mode (effect 0.25)",
        "replications_detail": reps,
    }


def synthetic(cfg: dict, seed: int, draws: int, replications: int) -> dict:
    c = synthetic_cfg(cfg)
    worlds = {
        "null_both": (0.0, "zero"),
        "positive_both": (0.02, "positive"),
        "negative_both": (-0.02, "negative"),
        "lagged_feature": (0.0, "lagged"),
    }
    out = {"seed": seed, "draws": draws, "worlds": {}}
    for name, (g, mode) in worlds.items():
        panel, ev = synthetic_world(seed, g, mode)
        a = bp.run_b1a(panel, c, draws, seed)
        b = bp.run_b1b(ev, c, draws, seed)
        r = bp.run_b1b_return(panel, c)
        out["worlds"][name] = {
            "planted": {"b1a_gamma": g, "b1b_mode": mode},
            "b1a": a,
            "b1b": b,
            "b1b_return": r,
            "decision": bp.decide(a, b, r, c),
        }
    if replications:
        out["monte_carlo"] = monte_carlo(seed, draws, replications)
    return out


# ----------------------------------------------------------------------------- real inputs


def real_inputs(cfg: dict, read_outcomes: bool) -> dict:
    """Corpus, panel and events. With ``read_outcomes=False`` no label, forward return or
    volatility target is built."""
    import a2_run

    from pts.data.store import load_snapshot, resolve_snapshot
    from pts.experiment import rule_panel
    from pts.features import fundamentals as fu

    snaps = cfg["snapshots"]
    loaded = {k: load_snapshot(resolve_snapshot(v)) for k, v in snaps.items()}
    ident = {k: rg.snapshot_identity(m) for k, (m, _ds) in loaded.items()}
    cman, cds = loaded["text_corpus"]
    feats = cds["filing_features"].copy()
    for col in ("usable_session", "report_date", "filing_date"):
        feats[col] = pd.to_datetime(feats[col])
    feats["is_amendment"] = False
    end = pd.Timestamp(cfg["discovery"]["end"])
    spec = dict(a2_run.UNIVERSES["sp500"], snapshot=snaps["prices"])
    pman, pds = loaded["prices"]
    panel = rule_panel(pds, spec["rule"], pd.Timestamp(spec["start"]), end)
    rg.guard_end(panel.close.index, end, "prices")
    dates = a2_run._decision_dates(panel.eligible, "ME")
    dates = dates[(dates >= pd.Timestamp(cfg["discovery"]["first_decision"])) & (dates <= end)]
    sig = b1a_signal_panel(feats, dates[:-1], cfg)
    _fman, fds = loaded["facts"]
    cmap = fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    # B-1b: events whose issuer is a point-in-time S&P 500 member at the origin
    ev = b1b_event_frame(feats, cfg)
    ev = ev[(ev["origin"] >= pd.Timestamp(cfg["discovery"]["start"])) & (ev["origin"] <= end)].copy()
    sym = []
    for o, g in ev.groupby("origin"):
        if o not in panel.member.index:
            sym.append(pd.Series(np.nan, index=g.index))
            continue
        members = list(panel.member.columns[panel.member.loc[o].fillna(False).astype(bool)])
        lk = a2_run.cik_lookup(cmap, "sp500", members, o)
        # one symbol per issuer: the alphabetically first listed share class (draft rev 3.1)
        inv = {}
        for k, v in sorted(lk.dropna().items()):
            inv.setdefault(int(v), k)
        sym.append(g["cik"].map(inv))
    ev["symbol"] = pd.concat(sym).reindex(ev.index) if sym else np.nan
    ev["member_at_origin"] = ev["symbol"].notna()
    rets = panel.close.pct_change(fill_method=None)
    sess = pd.DatetimeIndex(rets.index)
    last = sess[sess <= end][-1]
    mem = ev[ev["member_at_origin"]]
    vt = be.vol_targets(rets, mem.assign(cik=mem["symbol"]), cfg["b1b"]["horizon"], last, read_outcomes)
    vt["cik"] = mem["cik"].to_numpy()
    out = {
        "identity": ident,
        "feats": feats,
        "signals": sig,
        "events_all": ev,
        "events": vt,
        "dates": dates,
        "last_session": last,
        "corpus_manifest": cman,
    }
    if read_outcomes:
        _aman, aux = loaded["aux"]
        for k in ("first_xbrl_filed", "first_revenue_filed"):
            aux["first_revenue"][k] = pd.to_datetime(aux["first_revenue"][k])
        aux["sic_history"]["filed"] = pd.to_datetime(aux["sic_history"]["filed"])
        prepared = fu.prepare(fds["xbrl_facts"])
        _m, _p, _e, df = a2_run.universe_rows(
            "sp500", spec, cmap, aux, prepared, {}, print, end=str(end.date()), ds=(pman, pds)
        )
        nf = a2_run.rank_signals(df[df["excluded"].isna()].copy())
        df.loc[nf.index, cfg["b1a"]["fundamental_controls"]] = nf[cfg["b1a"]["fundamental_controls"]]
        mp = df.reset_index().merge(sig, on=["date", "cik"], how="left")
        mp["fiscal_change"] = mp["sim_rank_accession"].map(feats.set_index("accession")["fiscal_change"])
        out["panel"] = mp
    return out


def checks(inp: dict, cfg: dict, require_bound: bool) -> dict:
    """Every consistency check (inputs mode reports, real mode refuses on any problem)."""
    problems, pending = [], []
    for k, i in inp["identity"].items():
        if not i["id_matches_content"]:
            problems.append(f"snapshot {k} {i['snapshot_id']} does not hash to its id")
    for k, v in rg.mutable_refs(cfg["snapshots"]).items():
        (problems if require_bound else pending).append(f"snapshot {k} is the mutable alias {v}")
    freeze = json.loads((ROOT / "reports" / "b0" / "parser_v3_freeze.json").read_text())["sha256"]
    if inp["corpus_manifest"].get("parser_v3_sha256") != freeze:
        problems.append("the corpus was not built with the frozen parser v3")
    for k in ("facts", "aux"):
        built, used = (
            inp["corpus_manifest"].get(f"{k}_snapshot"),
            inp["identity"].get(k, {}).get("snapshot_id"),
        )
        if built and used and built != used:
            problems.append(f"the corpus was built with {k} snapshot {built} but the run uses {used}")
    if inp["corpus_manifest"].get("limit"):
        problems.append(
            f"the corpus was built with --limit {inp['corpus_manifest']['limit']} "
            "(a quick check, not the full corpus)"
        )
    end = pd.Timestamp(cfg["discovery"]["end"])
    sig, ev = inp["signals"], inp["events"]
    if pd.to_datetime(sig["date"]).max() > end:
        problems.append("a formation date after the discovery end")
    used = inp["feats"].set_index("accession")["usable_session"]
    acc = sig["sim_rank_accession"].dropna()
    late = (
        pd.to_datetime(acc.map(used)).to_numpy() > pd.to_datetime(sig.loc[acc.index, "date"]).to_numpy()
    ).sum()
    if late:
        problems.append(f"{late} signals use a filing not yet usable at the formation date")
    el = ev[ev["eligible"].fillna(False).astype(bool)]
    if len(el) and pd.to_datetime(el["window_end"]).max() > pd.Timestamp(inp["last_session"]):
        problems.append("a B-1b target window ends after the last discovery session")
    if el.empty:
        problems.append("no eligible B-1b event")
    if sig["sim_rank"].notna().sum() == 0:
        problems.append("no B-1a signal")
    shas = {
        "b1a_signal_set_sha256": signal_set_sha(sig),
        "b1b_event_set_sha256": event_set_sha(el),
        **{k: rg.file_sha256(ROOT / f) for k, f in PINNED_FILES.items()},
    }
    b = cfg.get("binding") or {}
    for k, v in shas.items():
        if not b.get(k):
            (problems if require_bound else pending).append(f"binding.{k} not set (now {v})")
        elif b[k] != v:
            problems.append(f"binding.{k} {b[k][:12]} differs from the inputs {v[:12]}")
    return {"ok": not problems, "problems": problems, "pending": pending, **shas}


def inputs_summary(inp: dict, cfg: dict) -> dict:
    sig, ev, alle = inp["signals"], inp["events"], inp["events_all"]
    cov = sig.groupby("date")["sim_rank"].apply(lambda s: float(s.notna().mean()))
    return {
        "snapshots": {k: v["snapshot_id"] for k, v in inp["identity"].items()},
        "b1a": {
            "formation_months": int(sig["date"].nunique()),
            "signal_names_per_month_median": float(sig.groupby("date")["sim_rank"].count().median()),
            "coverage_of_firms_with_any_filing_mean": round(float(cov.mean()), 4),
            "sensitivity_columns_present": [
                c for c in sig.columns if c.endswith("_rank") or c.endswith("_reversed")
            ],
        },
        "b1b": {
            "events_in_window": len(alle),
            "member_at_origin": int(alle["member_at_origin"].sum()),
            "reasons": ev["reason"].fillna("eligible").value_counts().to_dict(),
            "eligible": int(ev["eligible"].fillna(False).sum()),
            "origin_months": int(
                pd.to_datetime(ev.loc[ev["eligible"].fillna(False).astype(bool), "origin"])
                .dt.to_period("M")
                .nunique()
            ),
            "events_by_year": ev[ev["eligible"].fillna(False).astype(bool)]
            .groupby(pd.to_datetime(ev["origin"]).dt.year)
            .size()
            .to_dict(),
            "last_session": str(pd.Timestamp(inp["last_session"]).date()),
        },
    }


# ----------------------------------------------------------------------------- real run


def run_real(cfg: dict, sha_a: str | None, sha_b: str | None, repeat_of: str | None) -> tuple[dict, Path]:
    git = ledger.git_info(ROOT)
    if git.get("dirty") or git.get("commit") in (None, "", "unknown"):
        raise rg.Refused(
            f"refused: the git tree must be a clean commit (dirty files: {git.get('dirty_files')})"
        )
    shas = {
        "b1a": rg.check_prereg_frozen(ROOT / cfg["prereg_files"]["b1a"], sha_a, cfg),
        "b1b": rg.check_prereg_frozen(ROOT / cfg["prereg_files"]["b1b"], sha_b, cfg),
    }
    mutable = rg.mutable_refs(cfg["snapshots"])
    if mutable:
        raise rg.Refused(f"refused: mutable snapshot aliases in a frozen run: {mutable}")
    for k in ("b1a_signal_set_sha256", "b1b_event_set_sha256", *PINNED_FILES):
        if not (cfg.get("binding") or {}).get(k):
            raise rg.Refused(f"refused: binding.{k} is not set in the config")
    rg.check_prior_attempts(ledger.read_trials(LEDGER), ATTEMPT, OUTCOME, repeat_of)
    path = OUT / f"b1_primary__{cfg['snapshots']['text_corpus']}__{shas['b1a'][:8]}{shas['b1b'][:8]}.json"
    rg.check_no_overwrite(path)
    pre = real_inputs(cfg, read_outcomes=False)
    chk = checks(pre, cfg, require_bound=True)
    if chk["problems"]:
        raise rg.Refused("refused before any outcome was read:\n  " + "\n  ".join(chk["problems"]))
    record = {
        **ATTEMPT,
        "status": "started",
        "prereg_sha256": shas,
        "config_sha256": rg.config_sha256(cfg),
        "b1a_signal_set_sha256": chk["b1a_signal_set_sha256"],
        "b1b_event_set_sha256": chk["b1b_event_set_sha256"],
        "snapshots": {k: v["snapshot_id"] for k, v in pre["identity"].items()},
        "report": str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
        "repeat_of": repeat_of,
        "git": git,
    }
    attempt = ledger.append_trial(record, path=LEDGER)
    try:
        inp = real_inputs(cfg, read_outcomes=True)
        if checks(inp, cfg, require_bound=True)["problems"]:
            raise RuntimeError("inputs changed between the preflight and the run")
        a = bp.run_b1a(inp["panel"], cfg)
        b = bp.run_b1b(inp["events"], cfg)
        r = bp.run_b1b_return(inp["panel"], cfg)
        if (
            a["effective"]["draws"] != cfg["inference"]["bootstrap_draws"]
            or b["effective"]["seed"] != cfg["inference"]["seed"]
        ):
            raise RuntimeError("effective parameters differ from the frozen config")
        rep = {
            "experiment": "b1_primary",
            "mode": "real",
            "attempt_trial_id": attempt["trial_id"],
            "prereg_sha256": shas,
            "config_sha256": rg.config_sha256(cfg),
            "git": git,
            "preflight": chk,
            "inputs": inputs_summary(inp, cfg),
            "b1a": a,
            "b1b": b,
            "b1b_return": r,
            "decision": bp.decide(a, b, r, cfg),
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
            "report_sha256": rg.file_sha256(path),
            "decision": {h: rep["decision"][h]["outcome"] for h in ("B-1a", "B-1b")},
        },
        path=LEDGER,
    )
    return rep, path


# ----------------------------------------------------------------------------- pin


def pin_text(cfg_text: str, report: dict) -> str:
    """Write the inputs report's exact snapshot ids (for the mutable aliases) and binding hashes
    into the config text, keeping every comment. Refuses a report with any problem."""
    import re

    chk = report.get("checks") or {}
    if not chk.get("ok") or chk.get("problems"):
        raise rg.Refused(f"refused: the inputs report has problems: {chk.get('problems')}")
    out = cfg_text
    for k, sid in report["snapshots"].items():
        pat = re.compile(rf"^(\s+{k}:\s*)(\S+)(.*)$", re.M)
        m = pat.search(out)
        if m is None:
            raise rg.Refused(f"refused: snapshots.{k} not found in the config")
        if rg.is_mutable_ref(m.group(2).strip('"')):
            out = out[: m.start()] + f'{m.group(1)}"{sid}"{m.group(3)}' + out[m.end() :]
        elif m.group(2).strip('"') != sid:
            raise rg.Refused(f"refused: snapshots.{k} is {m.group(2)} but the inputs used {sid}")
    for k in ("b1a_signal_set_sha256", "b1b_event_set_sha256", *PINNED_FILES):
        pat = re.compile(rf"^(\s+{k}:\s*)(\S+)(.*)$", re.M)
        m = pat.search(out)
        if m is None:
            raise rg.Refused(f"refused: binding.{k} not found in the config")
        if m.group(2) not in ("null", chk[k]):
            raise rg.Refused(f"refused: binding.{k} is already {m.group(2)}")
        out = out[: m.start()] + f"{m.group(1)}{chk[k]}{m.group(3)}" + out[m.end() :]
    return out


# ----------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "synthetic", "inputs", "pin", "real"])
    ap.add_argument("--inputs-report", default=None, help="pin mode: the inputs JSON to pin from")
    ap.add_argument("--config", default=None, help="config file (not in real mode)")
    ap.add_argument("--draws", type=int, default=None, help="bootstrap draws, synthetic only")
    ap.add_argument("--seed", type=int, default=None, help="synthetic seed (default 11)")
    ap.add_argument("--replications", type=int, default=None, help="synthetic Monte Carlo replications")
    ap.add_argument("--out", default=None, help="output folder (not in real mode)")
    ap.add_argument("--prereg-sha256-b1a", default=None)
    ap.add_argument("--prereg-sha256-b1b", default=None)
    ap.add_argument("--repeat-after-failed-attempt", default=None, help="real mode only")
    a = ap.parse_args(argv)
    if a.mode == "real":
        rg.check_forbidden_args(vars(a), REAL_FORBIDDEN_ARGS)
    elif a.repeat_after_failed_attempt is not None:
        raise SystemExit("refused: --repeat-after-failed-attempt is for real mode only")
    elif (a.draws is not None or a.replications is not None) and a.mode != "synthetic":
        raise SystemExit("refused: --draws and --replications are for synthetic mode only")
    if a.mode == "pin":
        if not a.inputs_report:
            raise SystemExit("refused: pin needs --inputs-report reports/b1/inputs__<corpus id>.json")
        cfg_path = Path(a.config) if a.config else CONFIG
        new_text = pin_text(cfg_path.read_text(), json.loads(Path(a.inputs_report).read_text()))
        cfg_path.write_text(new_text)
        print(f"pinned {cfg_path.name}; config sha256 now {rg.config_sha256(load_config(cfg_path))}")
        return 0
    cfg = load_config(Path(a.config) if a.config else CONFIG)
    out = Path(a.out) if a.out else OUT
    meta = {
        "experiment": "b1_primary",
        "mode": a.mode,
        "config_sha256": rg.config_sha256(cfg),
        "prereg_status": {
            k: rg.prereg_status((ROOT / v).read_text()) for k, v in cfg["prereg_files"].items()
        },
        "git": ledger.git_info(ROOT),
    }
    status = 0
    if a.mode == "real":
        rep, path = run_real(cfg, a.prereg_sha256_b1a, a.prereg_sha256_b1b, a.repeat_after_failed_attempt)
        print(f"wrote {path.relative_to(ROOT)}")
        for h in ("B-1a", "B-1b"):
            print(f"{h}: {rep['decision'][h]['outcome']} ({rep['decision']['evidence_levels'][h]})")
        return 0
    if a.mode == "plan":
        rep = {**meta, **plan(cfg)}
        path = out / "plan.json"
    elif a.mode == "synthetic":
        seed = 11 if a.seed is None else a.seed
        rep = {**meta, **synthetic(cfg, seed, a.draws or 1000, a.replications or 0)}
        path = out / "synthetic" / f"b1_primary__synthetic__seed{seed}.json"
    else:
        inp = real_inputs(cfg, read_outcomes=False)
        chk = checks(inp, cfg, require_bound=False)
        rep = {**meta, **inputs_summary(inp, cfg), "checks": chk}
        path = out / f"inputs__{rep['snapshots']['text_corpus']}.json"
        status = 0 if chk["ok"] else 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rep, indent=1, default=_json_default))
    print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    if a.mode == "synthetic":
        for name, w in rep["worlds"].items():
            d = w["decision"]
            print(
                f"{name:15s} B-1a t {w['b1a']['partial_ic']['t']:6.2f} -> {d['B-1a']['outcome']:20s} "
                f"B-1b t {w['b1b']['regression']['t']:6.2f} "
                f"OOS R2 {w['b1b']['forecast'].get('oos_r2_vs_har', float('nan')):+.4f} "
                f"-> {d['B-1b']['outcome']}"
            )
        if "monte_carlo" in rep:
            print("Monte Carlo rejection rates:", rep["monte_carlo"]["rejection_rate"])
    elif a.mode == "inputs":
        print(json.dumps({"checks": rep["checks"], "b1b": rep["b1b"]}, indent=1, default=_json_default))
    else:
        for k, v in rep["power"].items():
            print(
                k,
                "MDE80",
                v["mde80_alpha_0025"],
                "power",
                v["power_alpha_0025"],
                "TOST@0",
                v["tost_pass_at_zero"],
            )
    return status


if __name__ == "__main__":
    raise SystemExit(main())
