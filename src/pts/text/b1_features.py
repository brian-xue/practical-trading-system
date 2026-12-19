"""B-1a / B-1b feature construction from the frozen parser-v3 corpus (point in time).

Pre-registration drafts: docs/prereg/B1A_DISCLOSURE_SIMILARITY_DRAFT.md and
docs/prereg/B1B_NEW_RISK_FACTORS_DRAFT.md (revision 2). Nothing here reads a price or return.

Timing. A filing's ``usable_session`` is one session after its first executable open (the first
09:30 open at least 30 minutes after SEC acceptance, :func:`pts.data.edgar.executable_session`).
A monthly portfolio formed at the close of session ``d`` may use a filing only if
``usable_session <= d``; a B-1b forecast is made at the close of ``usable_session``.

Ranks. A value is ranked within its cohort, (base form, calendar quarter of the fiscal period
end), among the cohort's filings that are usable at the ranking date, so a level shift that hits
one cohort (the November 2020 Regulation S-K change, 2020 pandemic text) cannot read as
firm-level news, and no filing is ranked against filings that were not yet public. A cohort with
fewer than ``min_cohort`` usable values is pooled with the preceding cohort of the same form;
below that again the value is not ranked.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from pts.text import measures, sections

# A fixed list of English function words, the one B-0 used (scripts/b0_text_audit.py, gate 3a).
STOPWORDS = frozenset(
    "the of and to in a or for by on is be as are with that this its our we any at from an which "
    "such not other have has may will been these their it these also if than into all were was "
    "could would should can under each more no those there they them but upon only including".split()
)
SIM_SECTIONS = {"10-K": ("mdna", "risk_factors"), "10-Q": ("mdna",)}
MEASURES = ("cosine_nostop", "cosine_raw", "cosine_tfidf", "jaccard", "new_share", "removed_share")


def cosine_nostop(current: str, prior: str) -> float:
    wc = [w for w in sections.words(current) if w not in STOPWORDS]
    wp = [w for w in sections.words(prior) if w not in STOPWORDS]
    return measures.cosine(Counter(wc), Counter(wp))


def pair_measures(current: str, prior: str, tfidf=None) -> dict:
    """All B-1 measures for one section pair, both texts already boilerplate-stripped.

    Sentence measures count unique normalised sentences (numbers masked, at least 6 words):
    duplicates within a document count once; new_share = |current - prior| / |current| and
    removed_share = |prior - current| / |prior| over those sets. ``tfidf`` is an optional pair
    of TF-IDF vectors built with document frequencies known at the current filing's time."""
    m = measures.change_measures(current, prior)
    out = {
        "cosine_raw": m["cosine"],
        "cosine_nostop": cosine_nostop(current, prior),
        "jaccard": m["jaccard"],
        "new_share": m["new_share"],
        "removed_share": m["removed_share"],
        "words_current": len(sections.words(current)),
        "sentences_current": len({measures.sentence_key(s) for s in measures.sentences(current)}),
    }
    out["cosine_tfidf"] = measures.cosine(*tfidf) if tfidf is not None else float("nan")
    return out


def filing_similarity(sec: pd.DataFrame, value: str = "cosine_nostop") -> pd.DataFrame:
    """One B-1a similarity per filing from section rows (cik, accession, base_form, section,
    ``value``, words_current). 10-K: word-weighted mean over MD&A and Item 1A where the pair has
    a value (weights: current section words after boilerplate removal); 10-Q: MD&A only."""
    rows = []
    for (cik, acc, form), g in sec.groupby(["cik", "accession", "base_form"], sort=False):
        g = g[g["section"].isin(SIM_SECTIONS.get(form, ())) & g[value].notna() & (g["words_current"] > 0)]
        if g.empty:
            v, used = np.nan, ""
        else:
            w = g["words_current"].to_numpy(float)
            v = float(np.average(g[value].to_numpy(float), weights=w))
            used = "+".join(sorted(g["section"]))
        rows.append({"cik": cik, "accession": acc, "base_form": form, value: v, "sections_used": used})
    return pd.DataFrame(rows)


def cohort_key(base_form: pd.Series, report_date: pd.Series) -> pd.Series:
    q = pd.to_datetime(report_date).dt.to_period("Q").astype(str)
    return base_form.astype(str) + ":" + q


def _prev_quarter(key: str) -> str:
    form, q = key.split(":")
    return f"{form}:{(pd.Period(q, 'Q') - 1)}"


def cohort_ranks(filings: pd.DataFrame, asof, value: str, min_cohort: int = 30) -> pd.Series:
    """Rank in [-0.5, 0.5] of each usable filing's ``value`` within its cohort at ``asof``.

    ``filings`` needs accession, base_form, report_date, usable_session and ``value``. Only
    filings with usable_session <= asof and a value take part, so appending later filings never
    changes a rank at ``asof``. Index of the result: accession."""
    t = pd.Timestamp(asof)
    f = filings[(pd.to_datetime(filings["usable_session"]) <= t) & filings[value].notna()]
    if f.empty:
        return pd.Series(dtype=float)
    key = cohort_key(f["base_form"], f["report_date"])
    by = {k: g for k, g in f.assign(_k=key.to_numpy()).groupby("_k")}
    out = {}
    for k, g in by.items():
        ref = g
        if len(ref) < min_cohort:
            prev = by.get(_prev_quarter(k))
            ref = pd.concat([g, prev]) if prev is not None else g
        if len(ref) < min_cohort:
            continue
        vals = ref[value].to_numpy(float)
        for acc, v in zip(g["accession"], g[value].to_numpy(float), strict=True):
            below = float((vals < v).sum()) + 0.5 * float((vals == v).sum())
            out[acc] = below / len(vals) - 0.5
    return pd.Series(out, dtype=float)


def monthly_signal(
    filings: pd.DataFrame,
    dates,
    value: str,
    forms: tuple[str, ...] = ("10-K", "10-Q"),
    max_age_days: int = 183,
    min_cohort: int = 30,
) -> pd.DataFrame:
    """Firm signal at each formation date: the cohort rank of the firm's most recent original
    filing of ``forms`` usable by that date. A firm whose latest filing has no value, or is
    older than ``max_age_days``, has no signal (no fall-back to an older filing). Columns:
    date, cik, accession, base_form, signal, age_days, fresh (first month the filing is used)."""
    f = filings[filings["base_form"].isin(forms) & ~filings.get("is_amendment", False)].copy()
    f["usable_session"] = pd.to_datetime(f["usable_session"])
    f = f.dropna(subset=["usable_session"]).sort_values(["cik", "usable_session", "accession"])
    rows = []
    prev_d = None
    for d in pd.DatetimeIndex(dates):
        cur = f[f["usable_session"] <= d]
        if cur.empty:
            prev_d = d
            continue
        latest = cur.groupby("cik").tail(1)
        age = (d - latest["usable_session"]).dt.days
        latest = latest[age <= max_age_days]
        ranks = cohort_ranks(f, d, value, min_cohort)
        sig = latest["accession"].map(ranks)
        fresh = (
            latest["usable_session"] > prev_d if prev_d is not None else pd.Series(True, index=latest.index)
        )
        rows.append(
            pd.DataFrame(
                {
                    "date": d,
                    "cik": latest["cik"].to_numpy(),
                    "accession": latest["accession"].to_numpy(),
                    "base_form": latest["base_form"].to_numpy(),
                    "signal": sig.to_numpy(float),
                    "age_days": (d - latest["usable_session"]).dt.days.to_numpy(),
                    "fresh": np.asarray(fresh, dtype=bool),
                }
            )
        )
        prev_d = d
    if not rows:
        return pd.DataFrame(columns=["date", "cik", "accession", "base_form", "signal", "age_days", "fresh"])
    return pd.concat(rows, ignore_index=True)


def fiscal_change_flag(filings: pd.DataFrame) -> pd.Series:
    """True where the comparable pair's fiscal period ends are not about a year apart (more
    than 45 days off 365): a fiscal-year change or a transition period. Kept in the primary
    sample, dropped in a sensitivity."""
    rd = pd.to_datetime(filings["report_date"])
    prior_rd = filings["prior"].map(dict(zip(filings["accession"], rd, strict=False)))
    gap = (rd - pd.to_datetime(prior_rd)).dt.days
    return (gap - 365).abs() > 45


def b1b_events(filings: pd.DataFrame, value: str = "new_share", min_cohort: int = 30) -> pd.DataFrame:
    """B-1b event set: original 10-Ks with an Item 1A pair measure, each ranked within its cohort
    at its own usable session (the forecast origin). Columns: cik, accession, origin, x, raw."""
    f = filings[(filings["base_form"] == "10-K") & ~filings.get("is_amendment", False)].copy()
    f["usable_session"] = pd.to_datetime(f["usable_session"])
    f = f.dropna(subset=["usable_session", value])
    rows = []
    for d, g in f.groupby("usable_session"):
        ranks = cohort_ranks(f, d, value, min_cohort)
        for r in g.itertuples(index=False):
            rows.append(
                {
                    "cik": int(r.cik),
                    "accession": r.accession,
                    "origin": d,
                    "x": float(ranks.get(r.accession, np.nan)),
                    "raw": float(getattr(r, value)),
                }
            )
    ev = pd.DataFrame(rows, columns=["cik", "accession", "origin", "x", "raw"])
    return ev.dropna(subset=["x"]).sort_values(["origin", "cik"]).reset_index(drop=True)
