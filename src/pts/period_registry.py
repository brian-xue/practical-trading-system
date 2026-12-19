"""Period-access registry: which signal family has looked at which years, and how.

Brian (2026-12-17): "Maintain a period-access registry for each signal family. Record the
purpose, specification, data snapshot, results inspected and previous accesses."

The registry is built from the trial ledger only, so it records what was actually run. Every
ledger row printed its results to the operator, so every logged access counts as inspected.
Each access is placed in calendar blocks; a block a family has never touched in a universe is
the only place a new test of that family can count as historical replication on project-
uninspected data.

Five kinds of evidence are kept apart (validation plan rev 2):

- ``discovery``: exploratory or discovery research, including screens and pilots;
- ``historical_replication``: a pre-registered run on a block this family has not seen;
- ``project_locked_validation``: the one pre-registered look at the locked 2022-2026 block;
- ``post_publication``: a historical block that lies after the literature sample that
  proposed the signal (a property of the block, recorded beside the access kind);
- ``forward``: data that did not exist when the specification was fixed (2027 onward).

Re-reading a block that was already seen (exploratory or diagnostic reuse) is recorded as
``reuse`` and is never independent evidence.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

import pandas as pd

from pts.locked import DIAGNOSTIC, PURPOSE, REUSE, universe_key

BLOCKS: list[tuple[str, str, str]] = [
    ("pre_2012", "1990-01-01", "2011-12-31"),
    ("2012_2016", "2012-01-01", "2016-12-31"),
    ("2017_2021", "2017-01-01", "2021-12-31"),
    ("2022_2026", "2022-01-01", "2026-12-31"),
    ("forward_2027", "2027-01-01", "2099-12-31"),
]

# Strategy or signal name -> economic family. A run can touch more than one family.
FAMILY_OF: dict[str, list[str]] = {
    "trend_vol_target": ["trend_and_vol_targeting"],
    "vrp_overlay": ["variance_risk_premium"],
    "cross_section_momentum": ["price_momentum"],
    "cross_section_low_vol": ["low_volatility"],
    "low_vol_filter": ["low_volatility"],
    "earnings_drift": ["earnings_surprise"],
    "insider_purchases": ["insider_purchases"],
    "ml_rank": ["price_feature_ml"],
    "ml_filter": ["price_feature_ml"],
    "composite_rank": ["price_feature_ml"],
    "composite_vol_high": ["price_feature_ml"],
    "avellaneda_lee_pca": ["residual_reversal"],
    "gross_profitability": ["profitability"],
    "operating_profitability": ["profitability"],
    "roa": ["profitability"],
    "f_score": ["quality_composite"],
    "net_share_issuance": ["net_issuance"],
    "accruals": ["accruals"],
    "asset_growth": ["investment"],
    "book_to_market": ["value"],
    "earnings_yield": ["value"],
    "cash_flow_yield": ["value"],
    "fundamental_score": ["profitability", "net_issuance"],
}

# Fallback for ledger rows that carry no strategy or signal name.
FAMILY_OF_HYPOTHESIS: dict[str, list[str]] = {
    "D-0": ["variance_risk_premium"],
    # A-3 rows without a strategy name (the complete-month audit) use the composite's families
    "A-3": ["profitability", "net_issuance"],
    # B-1a / B-1b (filing text): one attempt row covers both primaries and the secondary return test
    "B1": ["disclosure_similarity", "risk_factor_change"],
}

# Approximate last year of the sample in the paper that proposed or popularised the family.
# Blocks after this year are post-publication; earlier blocks overlap the published evidence.
# These are reference points for judging independence, not precise citations.
LITERATURE: dict[str, dict] = {
    "trend_and_vol_targeting": {"refs": "Moskowitz-Ooi-Pedersen 2012; Moreira-Muir 2017", "sample_end": 2015},
    "variance_risk_premium": {"refs": "Bollerslev-Tauchen-Zhou 2009; Corsi 2009 (HAR)", "sample_end": 2007},
    "price_momentum": {"refs": "Jegadeesh-Titman 1993; Asness-Moskowitz-Pedersen 2013", "sample_end": 2011},
    "low_volatility": {"refs": "Ang-Hodrick-Xing-Zhang 2006; Frazzini-Pedersen 2014", "sample_end": 2012},
    "earnings_surprise": {"refs": "Bernard-Thomas 1989; Chordia-Shivakumar 2006", "sample_end": 2005},
    "insider_purchases": {"refs": "Lakonishok-Lee 2001; Cohen-Malloy-Pomorski 2012", "sample_end": 2007},
    "price_feature_ml": {"refs": "Gu-Kelly-Xiu 2020", "sample_end": 2016},
    "residual_reversal": {"refs": "Avellaneda-Lee 2010", "sample_end": 2007},
    "profitability": {"refs": "Novy-Marx 2013; Fama-French 2015; Ball et al. 2016", "sample_end": 2013},
    "quality_composite": {"refs": "Piotroski 2000; Asness-Frazzini-Pedersen 2019", "sample_end": 2016},
    "net_issuance": {"refs": "Daniel-Titman 2006; Pontiff-Woodgate 2008", "sample_end": 2003},
    "accruals": {"refs": "Sloan 1996", "sample_end": 1991},
    "investment": {"refs": "Cooper-Gulen-Schill 2008; Fama-French 2015", "sample_end": 2013},
    "value": {"refs": "Fama-French 1992; Fama-French 2015", "sample_end": 2013},
    "earnings_reaction": {"refs": "Chan-Jegadeesh-Lakonishok 1996; Brandt et al. 2008", "sample_end": 2003},
    "executive_departures": {"refs": "Warner et al. 1988; Huson-Parrino-Starks 2001", "sample_end": 1994},
    "restructuring_impairment": {"refs": "Francis-Hanna-Vincent 1996", "sample_end": 1992},
    "disclosure_similarity": {"refs": "Cohen-Malloy-Nguyen 2020 (lazy prices)", "sample_end": 2014},
    "risk_factor_change": {"refs": "Kravet-Muslu 2013; Campbell et al. 2014", "sample_end": 2010},
}

# Filing text is an input, not a return panel (Brian, 2026-12-19). SEC filings from 2008 on may be
# used to build point-in-time text features (comparable prior filings, boilerplate, vocabulary and
# document frequencies). That never makes a 2008-2016 return or volatility outcome eligible: the
# predictive block for text families is 2017-2021 and confirmation is forward only.
TEXT_INPUT_POLICY = {
    "text_construction_from": "2008-01-01",
    "allowed_uses": ["comparable prior filings", "boilerplate index", "vocabulary and document frequencies"],
    "outcome_blocks": ["2017_2021"],
    "not_used_for_outcomes": {
        "pre_2012 and 2012_2016": "stock panel infeasible on free data",
        "2022_2026": "locked validation; not used by text families (confirmation is forward only)",
    },
    "confirmation": "forward only, after the specification is frozen",
    "basis": "Brian 2026-12-19 (B-1 brief, section 2)",
}

UNIVERSE_NAMES = {
    "membership": "sp500",
    "membership_ijh": "sp400",
    "membership_iwm": "r2000",
    "membership_ijr": "sp600",
}


STOCK_UNIVERSES = {"sp500", "sp400", "r2000", "sp600"}

# Which blocks may be used, and for what (Brian, 2026-12-17 15:12Z: forward-only confirmation;
# HISTORICAL_DATA_FEASIBILITY rev 4). Stock-level 2008-2016 failed the pre-set coverage
# thresholds (removed members covered 48.5% and 67.6%, at most about 63-69% with perfect symbol
# matching), so no predictive return experiment runs on it, exploratory or confirmatory. Years
# before 2008 were not measured; coverage only gets worse further back, so they are treated the
# same. The decision applies to stock universes only; the fixed ETF lists are unaffected.
INFEASIBLE = {
    "status": "infeasible_free_data",
    "return_experiments": False,
    "confirmation": False,
    "basis": "HISTORICAL_DATA_FEASIBILITY rev 4; Brian 2026-12-17 (forward-only confirmation)",
}


def eligibility(universe_name: str, block: str) -> dict:
    """What a block may be used for in a universe. ``confirmation`` is whether a first,
    pre-registered look there can still count as independent evidence for a family that has
    not seen it; the period registry decides whether the family has."""
    if universe_name in STOCK_UNIVERSES and block in ("pre_2012", "2012_2016"):
        return dict(INFEASIBLE)
    if block == "2022_2026":
        return {
            "status": "locked_validation",
            "return_experiments": True,
            "confirmation": True,
            "basis": "one pre-registered look per family; consumed once used (plan rev 4)",
        }
    if block == "forward_2027":
        return {
            "status": "forward",
            "return_experiments": True,
            "confirmation": True,
            "basis": "primary confirmation; a strategy's record starts only after its spec is frozen",
        }
    return {
        "status": "historical",
        "return_experiments": True,
        "confirmation": True,
        "basis": "eligible historical data; confirmation only if the family never saw this block",
    }


class PeriodIneligible(RuntimeError):
    """A predictive return experiment was asked for on a block that may not be used."""


def require_eligible(universe_name: str, block: str) -> None:
    """Refuse any predictive return experiment on a block marked infeasible. Call before
    reading returns, together with ``require_unseen`` for confirmatory runs."""
    e = eligibility(universe_name, block)
    if not e["return_experiments"]:
        raise PeriodIneligible(f"{universe_name} {block}: {e['status']} ({e['basis']})")


def strategy_name(config: dict) -> str | None:
    s = config.get("strategy")
    if isinstance(s, dict):
        return s.get("name")
    if isinstance(s, str):
        return s
    sig = config.get("signal")
    return sig if isinstance(sig, str) else None


def families(row: dict) -> list[str]:
    cfg = row.get("config") or {}
    fam = list(FAMILY_OF.get(strategy_name(cfg) or "", []))
    if not fam:
        fam = list(FAMILY_OF_HYPOTHESIS.get(row.get("hypothesis") or "", []))
    s = cfg.get("strategy")
    feats = (s.get("params") or {}).get("features", []) if isinstance(s, dict) else []
    if any(str(f).startswith("res_") for f in feats) and "residual_reversal" not in fam:
        fam.append("residual_reversal")
    return fam or ["unmapped:" + str(strategy_name(cfg) or row.get("hypothesis"))]


def universe(row: dict) -> str:
    cfg = row.get("config") or {}
    key = universe_key(cfg)
    if key == "unknown":
        lk = (row.get("locked") or {}).get("universe")
        if lk:
            key = lk
        else:
            s = cfg.get("strategy") if isinstance(cfg.get("strategy"), dict) else {}
            base = ((s.get("params") or {}).get("base") or {}).get("weights")
            if base:
                key = "fixed:" + ",".join(sorted(base))
    return UNIVERSE_NAMES.get(key, key)


def window(row: dict) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    w = row.get("window") or {}
    data = (row.get("config") or {}).get("data") or {}
    start = w.get("start") or w.get("first_decision") or data.get("first_decision")
    end = w.get("end") or data.get("end")
    return (pd.Timestamp(start) if start else None, pd.Timestamp(end) if end else None)


def blocks_touched(start: pd.Timestamp | None, end: pd.Timestamp | None) -> list[str]:
    if start is None or end is None:
        return []
    out = []
    for name, a, b in BLOCKS:
        if start <= pd.Timestamp(b) and end >= pd.Timestamp(a):
            out.append(name)
    return out


def access_kind(row: dict, block: str, seen_before: bool) -> str:
    purpose = row.get("purpose", "research")
    if purpose in (REUSE, DIAGNOSTIC):
        return "reuse"
    if purpose == PURPOSE:
        return "forward" if block == "forward_2027" else "project_locked_validation"
    if block == "forward_2027":
        return "forward"
    prereg = (row.get("config") or {}).get("prereg") or (row.get("locked") or {}).get("prereg_file")
    if prereg and not seen_before and purpose == "historical_replication":
        return "historical_replication"
    return "discovery"


def block_after_literature(family: str, block: str) -> bool | None:
    lit = LITERATURE.get(family)
    if not lit:
        return None
    start = int(dict((n, a) for n, a, _ in BLOCKS)[block][:4])
    return start > lit["sample_end"]


def build(rows: list[dict], generated_at: str | None = None) -> dict:
    rows = sorted(rows, key=lambda r: (r.get("logged_at") or "", r.get("trial_id") or ""))
    cells: dict[tuple[str, str, str], list] = defaultdict(list)
    for r in rows:
        start, end = window(r)
        cfg = r.get("config") or {}
        for fam in families(r):
            for blk in blocks_touched(start, end):
                key = (fam, universe(r), blk)
                prior = len(cells[key])
                cells[key].append(
                    {
                        "trial_id": r.get("trial_id"),
                        "hypothesis": r.get("hypothesis"),
                        "logged_at": r.get("logged_at"),
                        "purpose": r.get("purpose", "research"),
                        "role": r.get("role"),
                        "access_kind": access_kind(r, blk, prior > 0),
                        "experiment": r.get("experiment"),
                        "config_hash": r.get("config_hash"),
                        "prereg": cfg.get("prereg") or (r.get("locked") or {}).get("prereg_file"),
                        "prereg_sha256": (r.get("locked") or {}).get("prereg_sha256"),
                        "data_snapshot": r.get("data_snapshot"),
                        "window": [
                            str(start.date()) if start is not None else None,
                            str(end.date()) if end is not None else None,
                        ],
                        "results_inspected": True,
                        "prior_accesses_in_cell": prior,
                    }
                )
    fam_out: dict[str, dict] = {}
    for (fam, uni, blk), acc in sorted(cells.items()):
        f = fam_out.setdefault(fam, {"literature": LITERATURE.get(fam), "universes": {}})
        u = f["universes"].setdefault(uni, {"blocks": {}})
        kinds: dict[str, int] = defaultdict(int)
        for a in acc:
            kinds[a["access_kind"]] += 1
        u["blocks"][blk] = {
            "accesses": len(acc),
            "by_kind": dict(kinds),
            "hypotheses": sorted({a["hypothesis"] for a in acc if a["hypothesis"]}),
            "first_access": acc[0]["logged_at"],
            "last_access": acc[-1]["logged_at"],
            "block_after_literature_sample": block_after_literature(fam, blk),
            "runs": acc,
        }
    for fam, f in fam_out.items():
        for u in f["universes"].values():
            seen = set(u["blocks"])
            uni = next(k for k, v in f["universes"].items() if v is u)
            u["untouched_blocks"] = [
                {
                    "block": n,
                    "after_literature_sample": block_after_literature(fam, n),
                    "eligibility": eligibility(uni, n)["status"],
                }
                for n, _, _ in BLOCKS
                if n not in seen
            ]
            u["untouched_and_eligible_for_replication"] = [
                x["block"]
                for x in u["untouched_blocks"]
                if x["block"] != "forward_2027" and eligibility(uni, x["block"])["confirmation"]
            ]
            u["locked_block_used"] = any(
                b.get("by_kind", {}).get("project_locked_validation") for b in u["blocks"].values()
            )
            u["locked_block_seen_before_lock"] = bool(
                u["blocks"].get("2022_2026", {}).get("by_kind", {}).get("discovery")
            )
    return {
        "generated_at": generated_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "blocks": [{"name": n, "start": a, "end": b} for n, a, b in BLOCKS],
        "block_eligibility": {
            "stock_universes": {n: eligibility("sp500", n) for n, _, _ in BLOCKS},
            "other_universes": {n: eligibility("fixed", n) for n, _, _ in BLOCKS},
        },
        "evidence_kinds": [
            "discovery",
            "reuse",
            "historical_replication",
            "project_locked_validation",
            "forward",
        ],
        "note": (
            "Built from the trial ledger. Every logged run printed its results, so every access "
            "counts as inspected. 'block_after_literature_sample' compares the block's first year "
            "with the approximate sample end of the paper that proposed the family; False means "
            "published evidence already covers part of that block."
        ),
        "families": fam_out,
    }


def summary_lines(reg: dict) -> list[str]:
    lines = []
    for fam, f in reg["families"].items():
        for uni, u in f["universes"].items():
            seen = ", ".join(
                f"{b} ({v['accesses']}: {'/'.join(f'{k} {n}' for k, n in v['by_kind'].items())})"
                for b, v in u["blocks"].items()
            )
            free = ", ".join(
                x["block"] + ("" if x["eligibility"] != "infeasible_free_data" else " (infeasible)")
                for x in u["untouched_blocks"]
                if x["block"] != "forward_2027"
            )
            lines.append(f"{fam:24s} {uni:12s} seen: {seen} | untouched: {free or '-'}")
    return lines


class PeriodAlreadySeen(RuntimeError):
    """A confirmatory or replication run was asked for on a block its family has already seen."""


def require_unseen(rows: list[dict], family: str, universe_name: str, block: str) -> None:
    """Refuse a confirmatory or historical-replication run on a (family, universe, block) cell
    that any logged run has already touched. Call before reading returns."""
    reg = build(rows, generated_at="check")
    cell = reg["families"].get(family, {}).get("universes", {}).get(universe_name, {}).get("blocks", {})
    if block in cell:
        ids = [r["trial_id"] for r in cell[block]["runs"]][:10]
        raise PeriodAlreadySeen(
            f"{family} on {universe_name} {block} already seen in {cell[block]['accesses']} runs, e.g. {ids}"
        )
