"""B-1a and B-1b analysis pipelines: the same code runs on synthetic worlds and, once the
pre-registrations are frozen and Brian approves, on the real panel (scripts/b1_run.py).

Inputs are plain frames, so the pipeline never knows whether a world is synthetic:

- B-1a monthly panel: date, cik, signal columns (cohort ranks in [-0.5, 0.5]), the price-feature
  ranks, the fundamental ranks (missing allowed), ``fwd`` (next-month return) and ``label``
  (its cross-sectional rank), plus optional ``fresh``, ``fiscal_change``, ``financial``,
  ``division``.
- B-1b events: cik, accession, origin, x (cohort rank of the Item 1A new-sentence share) and the
  targets from :func:`pts.text.b1_eval.vol_targets`; sensitivity ranks as extra columns.

Every statistical choice comes from ``cfg`` (configs/experiments/b1_primary.yaml), and the
effective parameters are written into the result so the record can be checked against the
frozen config.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from pts.evaluate import benjamini_hochberg
from pts.text import b1_eval as be


def _issuer_cluster_ic_t(panel: pd.DataFrame, signal: str, price_cols, fund_cols, min_n: int) -> float | None:
    """Pooled diagnostic: label rank on the residualised signal, issuer-clustered t."""
    rows = []
    for _d, g in panel.dropna(subset=[signal, "label", *price_cols]).groupby("date"):
        if len(g) < min_n:
            continue
        r = be._resid(g[signal].to_numpy(float), be.control_matrix(g, price_cols, fund_cols))
        sd = r.std()
        if sd <= 0:
            continue
        lab = g["label"].rank().to_numpy(float)
        lab = (lab - lab.mean()) / lab.std()
        rows.append(pd.DataFrame({"x": (r - r.mean()) / sd, "y": lab, "cik": g["cik"].to_numpy()}))
    if not rows:
        return None
    d = pd.concat(rows, ignore_index=True)
    X = d[["x"]].to_numpy(float)
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ d["y"].to_numpy(float)
    u = d["y"].to_numpy(float) - X @ b
    se = be.cluster_se(X, u, d["cik"].to_numpy(), XtX_inv)[0]
    return float(b[0] / se) if se > 0 else None


def run_b1a(panel: pd.DataFrame, cfg: dict, draws: int | None = None, seed: int | None = None) -> dict:
    c = cfg["b1a"]
    inf = cfg["inference"]
    draws = inf["bootstrap_draws"] if draws is None else draws
    seed = inf["seed"] if seed is None else seed
    pc, fc = c["price_controls"], c["fundamental_controls"]
    lag, min_n = c["nw_lag"], c["min_names"]
    panel, n_dup = be.one_row_per_issuer(panel)
    ic = be.partial_ic(panel, c["signal"], "label", pc, fc, min_n)
    test = be.nw_test(ic, lag)
    boot = be.block_bootstrap_mean_p(ic, c["bootstrap_block_months"], draws, seed)
    tw = be.monthly_ic_twoway(panel, c["signal"], "label", pc, fc, min_n)
    robust = bool(inf.get("robust_tost", True))
    tost_nw = be.tost_from(test["mean"], test["se"], c["tost_margin_ic"], test.get("df"))
    tost = (
        be.tost_robust(
            test["mean"],
            {"newey_west": test["se"], "bootstrap": boot.get("se"), "issuer_twoway": tw.get("se_twoway")},
            c["tost_margin_ic"],
            test.get("df"),
        )
        if robust
        else tost_nw
    )
    out = {
        "months": len(ic),
        "names_per_month_median": float(panel.dropna(subset=[c["signal"]]).groupby("date").size().median())
        if len(panel)
        else None,
        "partial_ic": test,
        "bootstrap": boot,
        "tost": tost,
        "tost_newey_west_only": tost_nw,
        "issuer_twoway": tw,
        "ic_by_year": {int(y): float(s.mean()) for y, s in ic.groupby(ic.index.year)},
        "duplicate_issuer_rows_dropped": int(n_dup),
    }
    out["positive_years"] = int(sum(v > 0 for v in out["ic_by_year"].values()))
    out["issuer_cluster_t"] = _issuer_cluster_ic_t(panel, c["signal"], pc, fc, min_n)
    econ = be.tilt_economics(panel, c["signal"], "fwd", c["half_spread"])
    if len(econ):
        net = be.nw_test(econ["net"], lag)
        out["economics"] = {
            "months": len(econ),
            "gross_mean": float(econ["gross"].mean()),
            "net_mean": float(econ["net"].mean()),
            "turnover_mean": float(econ["turnover"].mean()),
            "cost_mean": float(econ["cost"].mean()),
            "net_vs_threshold": be.nw_test(econ["net"] - c["economic_threshold_net_monthly"], lag),
            "net_test": net,
            "break_even_half_spread": float(econ["gross"].mean() / econ["turnover"].mean())
            if econ["turnover"].mean() > 0
            else None,
        }
    sens = {}
    for name, col in c.get("sensitivity_signals", {}).items():
        if col in panel:
            s_ic = be.partial_ic(panel, col, "label", pc, fc, min_n)
            sens[name] = be.nw_test(s_ic, lag) if len(s_ic) > 2 else {"n": len(s_ic)}
    if "fresh" in panel:
        # a firm with no usable filing at the date has no flag after the left merge: not fresh
        fresh = panel["fresh"].fillna(False).astype(bool)
        s_ic = be.partial_ic(panel[fresh], c["signal"], "label", pc, fc, min_n)
        sens["fresh_filings_only"] = be.nw_test(s_ic, lag) if len(s_ic) > 2 else {"n": len(s_ic)}
    if "fiscal_change" in panel:
        s_ic = be.partial_ic(
            panel[~panel["fiscal_change"].fillna(False).astype(bool)], c["signal"], "label", pc, fc, min_n
        )
        sens["no_fiscal_change"] = be.nw_test(s_ic, lag) if len(s_ic) > 2 else {"n": len(s_ic)}
    if "financial" in panel:
        nf = panel[panel["financial"] == False].dropna(subset=fc)  # noqa: E712
        s_ic = be.partial_ic(nf, c["signal"], "label", pc, fc, min_n)
        sens["non_financial_complete_case"] = be.nw_test(s_ic, lag) if len(s_ic) > 2 else {"n": len(s_ic)}
    if "division" in panel:
        sn = panel.copy()
        sn["sig_sn"] = sn.groupby(["date", "division"])[c["signal"]].rank(pct=True) - 0.5
        s_ic = be.partial_ic(sn, "sig_sn", "label", pc, fc, min_n)
        sens["sector_neutral"] = be.nw_test(s_ic, lag) if len(s_ic) > 2 else {"n": len(s_ic)}
    out["sensitivities"] = sens
    out["effective"] = {
        "draws": draws,
        "seed": seed,
        "nw_lag": lag,
        "min_names": min_n,
        "bootstrap_block_months": c["bootstrap_block_months"],
    }
    return out


def run_b1b(ev: pd.DataFrame, cfg: dict, draws: int | None = None, seed: int | None = None) -> dict:
    c = cfg["b1b"]
    inf = cfg["inference"]
    draws = inf["bootstrap_draws"] if draws is None else draws
    seed = inf["seed"] if seed is None else seed
    elig = ev[ev["eligible"].fillna(False).astype(bool)] if "eligible" in ev else ev
    reasons = ev["reason"].fillna("eligible").value_counts().to_dict() if "reason" in ev else {}
    reg = be.b1b_regression(elig, c["dk_lag"])
    boot = be.b1b_bootstrap(elig, c["bootstrap_block_months"], draws, seed)
    tost_dk = be.tost_from(reg["beta_x"], reg["se_dk"], c["tost_margin"], reg["df"])
    tost = (
        be.tost_robust(
            reg["beta_x"],
            {
                "driscoll_kraay": reg["se_dk"],
                "bootstrap": boot.get("se"),
                "issuer": reg.get("se_issuer"),
                "issuer_quarter_twoway": reg.get("se_twoway"),
            },
            c["tost_margin"],
            reg["df"],
        )
        if bool(inf.get("robust_tost", True))
        else tost_dk
    )
    out = {
        "events": len(ev),
        "reasons": {str(k): int(v) for k, v in reasons.items()},
        "regression": reg,
        "bootstrap": boot,
        "tost": tost,
        "tost_driscoll_kraay_only": tost_dk,
        "yearly_feb_apr": be.yearly_slopes(elig),
        "monthly_slopes": be.monthly_slopes(elig, c["dk_lag"]),
        "forecast": be.forecast_comparison(elig, c["min_train"], c["dk_lag"]),
    }
    sens = {}
    for name, col in c.get("sensitivity_ranks", {}).items():
        if col in elig and elig[col].notna().sum() > 50:
            sens[name] = be.b1b_regression(elig.assign(x=elig[col]).dropna(subset=["x"]), c["dk_lag"])
    if "fiscal_change" in elig:
        sens["no_fiscal_change"] = be.b1b_regression(
            elig[~elig["fiscal_change"].fillna(False).astype(bool)], c["dk_lag"]
        )
    if "origin" in elig:
        pre = elig[pd.to_datetime(elig["origin"]) < pd.Timestamp(c["reg_sk_break"])]
        post = elig[pd.to_datetime(elig["origin"]) >= pd.Timestamp(c["reg_sk_break"])]
        for name, part in (("before_reg_sk_change", pre), ("after_reg_sk_change", post)):
            if part["y"].notna().sum() > 100 and part["origin"].dt.to_period("M").nunique() > 3:
                sens[name] = be.b1b_regression(part, c["dk_lag"])
    out["sensitivities"] = sens
    out["effective"] = {
        "draws": draws,
        "seed": seed,
        "dk_lag": c["dk_lag"],
        "bootstrap_block_months": c["bootstrap_block_months"],
        "min_train": c["min_train"],
    }
    return out


def run_b1b_return(panel: pd.DataFrame, cfg: dict) -> dict:
    """Secondary: more new risk-factor text, lower next-month return (signal sign reversed)."""
    c = cfg["b1b_return"]
    pc = cfg["b1a"]["price_controls"]
    fc = cfg["b1a"]["fundamental_controls"] + c.get("extra_controls", [])
    panel, _n = be.one_row_per_issuer(panel)
    ic = be.partial_ic(panel, c["signal"], "label", pc, fc, cfg["b1a"]["min_names"])
    return {"months": len(ic), "partial_ic": be.nw_test(ic, c["nw_lag"])}


def decide(b1a: dict, b1b: dict, b1b_ret: dict | None, cfg: dict) -> dict:
    """Family-wise and secondary decisions and the six-way outcome per primary hypothesis."""
    a, b = cfg["b1a"], cfg["b1b"]
    a_test = cfg["inference"].get("b1a_issuer_test", "monthly_ic_twoway")
    if a_test == "monthly_ic_twoway":
        a_issuer_t = (b1a.get("issuer_twoway") or {}).get("t")
        a_issuer_p = (b1a.get("issuer_twoway") or {}).get("p")
    else:  # draft rev 3: pooled firm-month regression, issuer-clustered, normal reference
        a_issuer_t = b1a.get("issuer_cluster_t")
        a_issuer_p = be.cluster_p(a_issuer_t)
    fam = be.primary_family(
        {"B-1a": b1a["partial_ic"]["p"], "B-1b": b1b["regression"]["p"]},
        {"B-1a": b1a["bootstrap"]["p"], "B-1b": b1b["bootstrap"]["p"]},
        {"B-1a": a_issuer_p, "B-1b": be.cluster_p(b1b["regression"].get("t_issuer"))},
    )
    req = bool(cfg["inference"].get("require_issuer_cluster", True))
    sec_p = {
        "B-1b-return": (b1b_ret or {}).get("partial_ic", {}).get("p"),
        "B-1b-forecast-oos": (b1b["forecast"].get("se_improvement") or {}).get("p"),
        "B-1a-net-economic": (b1a.get("economics") or {}).get("net_vs_threshold", {}).get("p"),
    }
    sec_full, sec_missing = be.family_p(sec_p, list(sec_p))
    sec_q = benjamini_hochberg(sec_full)
    q = cfg["inference"]["secondary_fdr_q"]
    sec_pass = {k: (v is not None and v < q) for k, v in sec_q.items()}
    out = {
        "primary_holm": fam["holm"],
        "primary_holm_bootstrap": fam["holm_bootstrap"],
        "primary_holm_cluster": fam["holm_cluster"],
        "require_issuer_cluster": req,
        "b1a_issuer_test": a_test,
        "missing_p": {**fam["missing"], "secondary": sec_missing},
        "secondary_bh_q": sec_q,
        "secondary_pass": sec_pass,
    }
    ya = b1a.get("ic_by_year", {})
    out["B-1a"] = be.classify(
        b1a["partial_ic"]["t"],
        fam["holm"].get("B-1a"),
        fam["holm_bootstrap"].get("B-1a"),
        (b1a.get("economics") or {}).get("net_mean"),
        a["economic_threshold_net_monthly"],
        b1a["tost"],
        {
            "issuer_cluster_t": (a_issuer_t or 0) >= 1.645,
            "positive_years": sum(v > 0 for v in ya.values()) >= a["min_positive_years"],
            "net_economic_secondary": sec_pass["B-1a-net-economic"],
        },
        threshold_p=(b1a.get("economics") or {}).get("net_vs_threshold", {}).get("p"),
        cluster_holm_p=fam["holm_cluster"].get("B-1a"),
        require_cluster=req,
    )
    yb = b1b["yearly_feb_apr"]
    out["B-1b"] = be.classify(
        b1b["regression"]["t"],
        fam["holm"].get("B-1b"),
        fam["holm_bootstrap"].get("B-1b"),
        b1b["regression"]["beta_x"],
        b["economic_threshold"],
        b1b["tost"],
        {
            "issuer_cluster_t": (b1b["regression"].get("t_issuer") or 0) >= 1.645,
            "positive_years": yb.get("positive_years", 0) >= b["min_positive_years"],
            "forecast_secondary": sec_pass["B-1b-forecast-oos"],
        },
        threshold_p=_threshold_p(b1b["regression"], b["economic_threshold"]),
        cluster_holm_p=fam["holm_cluster"].get("B-1b"),
        require_cluster=req,
    )
    out["evidence_levels"] = {
        "B-1a": _level(out["B-1a"]["outcome"]),
        "B-1b": _level(out["B-1b"]["outcome"]),
        "note": "no historical outcome is level 3 (independently demonstrated profitability or usefulness); "
        "that needs a separately frozen prospective record",
    }
    return out


def _threshold_p(reg: dict, threshold: float) -> float | None:
    """One-sided p of beta > threshold with the primary SE and t(G - 1)."""
    se = reg.get("se_dk")
    if not se or se <= 0:
        return None
    return be.t_sf((reg["beta_x"] - threshold) / se, reg.get("df"))


def _level(outcome: str) -> str:
    return {
        "stop_equivalent": "0 (effect within the equivalence margin)",
        "stop_insufficient": "0 (insufficient evidence; not evidence of absence)",
        "inconclusive": "0 (inconclusive)",
        "supported_small": "1 (statistical evidence; economically small)",
        "supported_meaningful": "2a (statistical and economic evidence in history)",
        "eligible_prospective": "2b (candidate for a frozen prospective evaluation)",
    }.get(outcome, "?")


def power_tables(cfg: dict, counts: dict) -> dict:
    """Analytic power, assumptions labelled (pre-registration rev 2, section 7)."""
    p = cfg["power"]
    res = {}
    months = counts.get("b1a_months", p["b1a_months"])
    for infl in (1.0, p["b1a_nw_inflation"]):
        se = p["b1a_ic_monthly_sd"] / math.sqrt(months) * infl
        res[f"b1a_inflation_{infl}"] = {
            "assumption": f"monthly partial-IC sd {p['b1a_ic_monthly_sd']} (A-3 calibration), "
            f"{months} months, "
            f"serial-correlation inflation {infl}",
            "se": round(se, 4),
            "mde80_alpha_0025": round(be.mde(se, 0.025), 4),
            "mde80_alpha_005": round(be.mde(se, 0.05), 4),
            "power_alpha_0025": {
                str(e): round(be.power_one_sided(e, se, 0.025), 3) for e in p["b1a_effects"]
            },
            "tost_pass_at_zero": round(be.tost_power_at_zero(se, cfg["b1a"]["tost_margin_ic"]), 3),
        }
    n = counts.get("b1b_events", p["b1b_events"])
    for sig in p["b1b_resid_sd"]:
        for deff in p["b1b_design_effects"]:
            se = sig / math.sqrt(n * p["b1b_x_var"]) * math.sqrt(deff)
            res[f"b1b_sd{sig}_deff{deff}"] = {
                "assumption": f"residual sd {sig}, var(x) {p['b1b_x_var']}, {n} events, design effect {deff}",
                "se": round(se, 4),
                "mde80_alpha_0025": round(be.mde(se, 0.025), 4),
                "power_alpha_0025": {
                    str(e): round(be.power_one_sided(e, se, 0.025), 3) for e in p["b1b_effects"]
                },
                "tost_pass_at_zero": round(be.tost_power_at_zero(se, cfg["b1b"]["tost_margin"]), 3),
            }
    return res
