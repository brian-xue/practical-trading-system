"""A-3 fundamentals composite (Stage 2, Track A): equal weight across economic families.

Pre-registration: docs/prereg/A3_CONFIRMATION.md. The inputs are the A-2 signal ranks
(``scripts/a2_run.rank_signals``: each signal ranked among the date's eligible non-financial
members that have a value, scaled to [-0.5, 0.5], oriented so that high is the pre-registered
good direction; net share issuance is therefore already negated).

- Profitability family: gross profitability, operating profitability and ROA. These measure
  much the same thing, so they share one family weight: the family score is the mean of the
  member ranks a stock has.
- Issuance family: negative net share issuance.

The composite is the mean of the family scores a stock has, under one of two missing-data
rules, re-ranked to [-0.5, 0.5] among the stocks that have it:

- ``any_family``: at least one family score;
- ``all_families``: both family scores.

A missing signal is never filled with a value; a stock without the required families is not
scored and so is not held (and is not in the scored-universe benchmark).
"""

from __future__ import annotations

import pandas as pd

from pts.ml.features import rank_normalize

FAMILIES: dict[str, list[str]] = {
    "profitability": ["gross_profitability", "operating_profitability", "roa"],
    "issuance": ["net_share_issuance"],
}
MISSING_RULES = ("any_family", "all_families")


def family_scores(ranked: pd.DataFrame) -> pd.DataFrame:
    """Per row, the mean of the available member ranks of each family (NaN if none)."""
    return pd.DataFrame({f: ranked[cols].mean(axis=1, skipna=True) for f, cols in FAMILIES.items()})


def composite_raw(ranked: pd.DataFrame, rule: str = "any_family") -> pd.Series:
    if rule not in MISSING_RULES:
        raise ValueError(f"unknown missing-data rule {rule}")
    fam = family_scores(ranked)
    need = 1 if rule == "any_family" else len(FAMILIES)
    ok = fam.notna().sum(axis=1) >= need
    return fam.mean(axis=1, skipna=True).where(ok)


def composite(ranked: pd.DataFrame, rule: str = "any_family") -> pd.Series:
    """Composite rank in [-0.5, 0.5] per (date, symbol) row of ``ranked``."""
    raw = composite_raw(ranked, rule)
    wide = raw.unstack("symbol")
    return rank_normalize(wide, wide.notna()).stack().reindex(raw.index)


def coverage_patterns(ranked: pd.DataFrame) -> pd.Series:
    """Share of rows by which of the four inputs are present, e.g. 'gp op roa nsi' or 'none'."""
    short = {
        "gross_profitability": "gp",
        "operating_profitability": "op",
        "roa": "roa",
        "net_share_issuance": "nsi",
    }
    present = ranked[list(short)].notna()
    labels = present.apply(lambda r: " ".join(short[c] for c in short if r[c]) or "none", axis=1)
    return labels.value_counts(normalize=True)
