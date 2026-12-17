"""Point-in-time corpus statistics for filing text.

Every corpus-level quantity used to transform a filing (the boilerplate sentence set, document
frequencies for TF-IDF, peer reference distributions) must be computed only from filings that were
public when the transformed filing became available. The functions here make that explicit: each
query takes an ``asof`` timestamp and sees only documents whose availability time is at or before
it, and, by construction, adding documents that become available later cannot change the answer.

Three corpus windows are supported:
- ``expanding``: every document available at or before ``asof``;
- ``rolling``: documents available in ``(asof - lookback, asof]``;
- ``prior_year``: documents available in the calendar year before ``asof``'s year (a fixed set for
  the whole year, the cheapest and the easiest to audit).

When two filings of the same company are compared (current against prior), both are transformed
with the corpus state as of the current filing's availability time, so the comparison uses one
consistent, historically available transformation.
"""

from __future__ import annotations

import bisect
import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

import pandas as pd

from pts.text.measures import sentence_key, sentences, words

WINDOWS = ("expanding", "rolling", "prior_year")


def _ts(x) -> pd.Timestamp:
    t = pd.Timestamp(x)
    if t.tzinfo is not None:
        t = t.tz_convert("UTC").tz_localize(None)
    return t


@dataclass
class _Events:
    """For one key: availability times and the company of each document containing it, sorted."""

    times: list[pd.Timestamp] = field(default_factory=list)
    firms: list[int] = field(default_factory=list)

    def add(self, t: pd.Timestamp, firm: int) -> None:
        i = bisect.bisect_right(self.times, t)
        self.times.insert(i, t)
        self.firms.insert(i, firm)

    def distinct_firms(self, lo: pd.Timestamp | None, hi: pd.Timestamp, lo_inclusive: bool = False) -> int:
        j = bisect.bisect_right(self.times, hi)
        if lo is None:
            i = 0
        elif lo_inclusive:
            i = bisect.bisect_left(self.times, lo)
        else:
            i = bisect.bisect_right(self.times, lo)
        return len(set(self.firms[i:j]))

    def count(self, lo: pd.Timestamp | None, hi: pd.Timestamp, lo_inclusive: bool = False) -> int:
        j = bisect.bisect_right(self.times, hi)
        if lo is None:
            i = 0
        elif lo_inclusive:
            i = bisect.bisect_left(self.times, lo)
        else:
            i = bisect.bisect_right(self.times, lo)
        return j - i


def _bounds(asof: pd.Timestamp, window: str, lookback_days: int):
    """(lo, hi, lo_inclusive) of the corpus visible at ``asof``."""
    if window == "expanding":
        return None, asof, False
    if window == "rolling":
        return asof - pd.Timedelta(days=lookback_days), asof, False
    if window == "prior_year":
        y = asof.year - 1
        return pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y}-12-31 23:59:59.999999"), True
    raise ValueError(f"unknown window {window!r}; use one of {WINDOWS}")


class BoilerplateIndex:
    """Sentences shared by at least ``min_firms`` companies, as known at a point in time.

    Kept separately for each group (for example (form, section)); a group never sees another.
    """

    def __init__(self, min_firms: int = 5, window: str = "rolling", lookback_days: int = 3 * 365):
        if window not in WINDOWS:
            raise ValueError(f"unknown window {window!r}; use one of {WINDOWS}")
        self.min_firms = min_firms
        self.window = window
        self.lookback_days = lookback_days
        self._ev: dict[tuple, dict[str, _Events]] = {}

    def add(self, group: tuple, firm: int, available: object, text: str) -> None:
        t = _ts(available)
        idx = self._ev.setdefault(group, {})
        for k in {sentence_key(s) for s in sentences(text)}:
            idx.setdefault(k, _Events()).add(t, int(firm))

    def is_boilerplate(self, group: tuple, key: str, asof: object) -> bool:
        ev = self._ev.get(group, {}).get(key)
        if ev is None:
            return False
        lo, hi, inc = _bounds(_ts(asof), self.window, self.lookback_days)
        return ev.distinct_firms(lo, hi, inc) >= self.min_firms

    def strip(self, group: tuple, text: str, asof: object) -> tuple[str, float]:
        sents = sentences(text)
        if not sents:
            return "", 0.0
        keep = [s for s in sents if not self.is_boilerplate(group, sentence_key(s), asof)]
        return " ".join(keep), 1.0 - len(keep) / len(sents)


class DocFreqIndex:
    """Document frequencies for TF-IDF, as known at a point in time, kept per group."""

    def __init__(self, window: str = "expanding", lookback_days: int = 3 * 365):
        if window not in WINDOWS:
            raise ValueError(f"unknown window {window!r}; use one of {WINDOWS}")
        self.window = window
        self.lookback_days = lookback_days
        self._docs: dict[tuple, _Events] = {}
        self._terms: dict[tuple, dict[str, _Events]] = {}

    def add(self, group: tuple, firm: int, available: object, text: str) -> None:
        t = _ts(available)
        self._docs.setdefault(group, _Events()).add(t, int(firm))
        idx = self._terms.setdefault(group, {})
        for w in set(words(text)):
            idx.setdefault(w, _Events()).add(t, int(firm))

    def n_docs(self, group: tuple, asof: object) -> int:
        ev = self._docs.get(group)
        if ev is None:
            return 0
        lo, hi, inc = _bounds(_ts(asof), self.window, self.lookback_days)
        return ev.count(lo, hi, inc)

    def idf(self, group: tuple, term: str, asof: object) -> float:
        """Smoothed idf = log((1 + N) / (1 + df)) + 1 over the documents visible at ``asof``."""
        n = self.n_docs(group, asof)
        ev = self._terms.get(group, {}).get(term)
        df = 0
        if ev is not None:
            lo, hi, inc = _bounds(_ts(asof), self.window, self.lookback_days)
            df = ev.count(lo, hi, inc)
        return math.log((1 + n) / (1 + df)) + 1.0

    def tfidf(self, group: tuple, text: str, asof: object) -> Counter:
        tf = Counter(words(text))
        return Counter({w: c * self.idf(group, w, asof) for w, c in tf.items()})


def asof_cross_section(
    panel: pd.DataFrame,
    asof: object,
    value: str,
    available: str = "available",
    entity: str = "cik",
    max_age_days: int | None = None,
) -> pd.DataFrame:
    """The latest value of each entity known at ``asof`` (a cross-sectional reference set).

    Peer baselines, industry-relative ranks and reference distributions must be built from this,
    never from all values in a calendar period.
    """
    t = _ts(asof)
    av = pd.to_datetime(panel[available])
    if getattr(av.dt, "tz", None) is not None:
        av = av.dt.tz_convert("UTC").dt.tz_localize(None)
    p = panel.assign(_av=av)
    p = p[p["_av"] <= t]
    if max_age_days is not None:
        p = p[p["_av"] > t - pd.Timedelta(days=max_age_days)]
    p = p.sort_values("_av").groupby(entity, as_index=False).tail(1)
    return p.drop(columns="_av").dropna(subset=[value])


def asof_rank(
    panel: pd.DataFrame,
    asof: object,
    value: str,
    group: str | None = None,
    available: str = "available",
    entity: str = "cik",
    max_age_days: int | None = None,
) -> pd.Series:
    """Percentile ranks at ``asof`` among values known then, optionally within groups."""
    cs = asof_cross_section(panel, asof, value, available, entity, max_age_days)
    if cs.empty:
        return pd.Series(dtype=float)
    r = cs.groupby(group)[value].rank(pct=True) if group else cs[value].rank(pct=True)
    return pd.Series(r.to_numpy(), index=cs[entity].to_numpy(), name=value)


def build_boilerplate(
    docs: Iterable[tuple[tuple, int, object, str]], min_firms: int, window: str, lookback_days: int
) -> BoilerplateIndex:
    """Index ``(group, firm, available, text)`` records."""
    bp = BoilerplateIndex(min_firms=min_firms, window=window, lookback_days=lookback_days)
    for g, firm, av, text in docs:
        bp.add(g, firm, av, text)
    return bp
