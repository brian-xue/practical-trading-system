"""Transparent text measures for Track B (computed only from text known at acceptance).

- Year-over-year change against the comparable earlier filing (Lazy Prices, Cohen, Malloy and
  Nguyen 2020): cosine similarity of term counts, Jaccard similarity of word sets, the share of
  sentences that are new or were removed, and the log change in length.
- Boilerplate: sentences that appear, after normalising numbers and spacing, in the same section
  of at least ``min_firms`` different companies in the same year are removed before measuring.
- Word lists: a forward-looking list written here, and optional Loughran-McDonald (2011)
  categories read from a file the user supplies (its licence is the user's to check; it is never
  committed).
- Timing: a measure is usable from the first session the market trades after acceptance, plus a
  stated processing delay in sessions.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd

from pts.text.sections import words

FORWARD_LOOKING = frozenset(
    "anticipate anticipates anticipated expect expects expected intend intends intended plan plans planned "
    "believe believes estimate estimates estimated project projects projected forecast forecasts outlook "
    "will would may might could should target targets seek seeks continue likely potential".split()
)
_SENT = re.compile(r"(?<=[.!?;])\s+(?=[A-Z(\"'])|\n+")


def sentences(text: str, min_words: int = 6) -> list[str]:
    out = []
    for s in _SENT.split(text):
        s = s.strip()
        if len(s.split()) >= min_words:
            out.append(s)
    return out


def norm_sentence(s: str) -> str:
    s = s.lower()
    s = re.sub(r"\d[\d,.]*", "#", s)
    s = re.sub(r"[^a-z#%$ ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def sentence_key(s: str) -> str:
    return hashlib.sha1(norm_sentence(s).encode()).hexdigest()[:16]


def boilerplate_keys(docs: Iterable[tuple[int, str]], min_firms: int = 5) -> set[str]:
    """Normalised sentences found in at least ``min_firms`` different companies' text."""
    firms: dict[str, set[int]] = {}
    for cik, text in docs:
        for k in {sentence_key(s) for s in sentences(text)}:
            firms.setdefault(k, set()).add(cik)
    return {k for k, f in firms.items() if len(f) >= min_firms}


def strip_boilerplate(text: str, keys: set[str]) -> tuple[str, float]:
    sents = sentences(text)
    if not sents:
        return "", 0.0
    keep = [s for s in sents if sentence_key(s) not in keys]
    return " ".join(keep), 1.0 - len(keep) / len(sents)


def cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return float("nan")
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb)


def change_measures(current: str, prior: str) -> dict:
    """Similarity of a section to the same section of the comparable earlier filing."""
    wc, wp = words(current), words(prior)
    if not wc or not wp:
        return {k: float("nan") for k in ("cosine", "jaccard", "new_share", "removed_share", "log_len")}
    sc = {sentence_key(s) for s in sentences(current)}
    sp = {sentence_key(s) for s in sentences(prior)}
    a, b = set(wc), set(wp)
    return {
        "cosine": cosine(Counter(wc), Counter(wp)),
        "jaccard": len(a & b) / len(a | b),
        "new_share": len(sc - sp) / len(sc) if sc else float("nan"),
        "removed_share": len(sp - sc) / len(sp) if sp else float("nan"),
        "log_len": math.log(len(wc) / len(wp)),
    }


def word_share(tokens: list[str], vocab: frozenset[str] | set[str]) -> float:
    return sum(t in vocab for t in tokens) / len(tokens) if tokens else float("nan")


def load_lm_dictionary(path: Path) -> dict[str, frozenset[str]]:
    """Loughran-McDonald master dictionary CSV supplied by the user: a ``Word`` column and one
    column per category, where a nonzero value (the year a word was added) marks membership."""
    frame = pd.read_csv(path)
    cats = {}
    for col in (
        "Negative",
        "Positive",
        "Uncertainty",
        "Litigious",
        "Strong_Modal",
        "Weak_Modal",
        "Constraining",
    ):
        if col in frame.columns:
            sel = pd.to_numeric(frame[col], errors="coerce").fillna(0) != 0
            cats[col.lower()] = frozenset(frame.loc[sel, "Word"].astype(str).str.lower())
    if not cats:
        raise ValueError("no Loughran-McDonald category columns found")
    return cats


def tone_measures(text: str, lm: dict[str, frozenset[str]] | None = None) -> dict:
    t = words(text)
    out = {"words": len(t), "forward_looking": word_share(t, FORWARD_LOOKING)}
    for cat, vocab in (lm or {}).items():
        out[f"lm_{cat}"] = word_share(t, vocab)
    return out


def usable_session(first_session: pd.Series, sessions: pd.DatetimeIndex, delay: int) -> pd.Series:
    """Session ``delay`` trading days after the first session that trades with the filing."""
    sessions = pd.DatetimeIndex(sessions).normalize()
    pos = sessions.searchsorted(first_session.to_numpy(dtype="datetime64[ns]"), side="left") + delay
    ok = first_session.notna().to_numpy() & (pos < len(sessions))
    out = pd.Series(pd.NaT, index=first_session.index, dtype="datetime64[ns]")
    out[ok] = sessions[pos[ok]]
    return out


def cross_section_rank(values: pd.Series, groups: pd.Series) -> pd.Series:
    """Percentile rank within groups (industry or size), the neutralisation used before any test."""
    return values.groupby(groups).rank(pct=True)


def summary(values: Iterable[float]) -> dict:
    v = np.asarray([x for x in values if x is not None and not (isinstance(x, float) and math.isnan(x))])
    if v.size == 0:
        return {"n": 0}
    return {
        "n": int(v.size),
        "p10": float(np.quantile(v, 0.1)),
        "median": float(np.median(v)),
        "p90": float(np.quantile(v, 0.9)),
    }
