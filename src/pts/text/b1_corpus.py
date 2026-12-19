"""B-1 full text corpus: parse once, transform point in time, measure each comparable pair.

Used by scripts/b1_corpus.py. Nothing here reads a price or a return.

Three passes over the original (non-amended) 10-K and 10-Q filings:

1. ``parse_record`` turns one fetched document into the frozen parser-v3 sections, the parser-v2
   sections (for the pre-registered parser sensitivity) and a stop-word-free word count of the
   whole filing (for the full-document sensitivity). The script caches each record on disk.
2. Point-in-time corpora: the boilerplate sentence index (3-year rolling window, at least five
   companies, separately for each (form, section) and each parser version; the same rule as
   :class:`pts.text.pit.BoilerplateIndex`, stored compactly so the full corpus fits in memory) and
   quarterly document frequencies for the TF-IDF sensitivity.
3. ``pair_rows`` measures each filing against its comparable prior filing, both transformed with
   the corpus as it stood when the current filing became available.
"""

from __future__ import annotations

import bisect
import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable

import numpy as np
import pandas as pd

from pts.text import b1_features, measures, sections, sections_v2
from pts.text.pit import _bounds, _ts

PARSERS = {"v3": sections, "v2": sections_v2}
STATUS_OK = "ok"


# ----------------------------------------------------------------------------- pass 1


def parse_record(raw: bytes | str, base_form: str) -> dict:
    """Sections under both parser versions and the whole filing's stop-word-free word counts.
    Section text is kept only where the section was found (status ok)."""
    text = sections.filing_text(raw)
    out: dict = {"text_chars": len(text)}
    for tag, mod in PARSERS.items():
        secs = {}
        for name, sec in mod.extract_sections(text, base_form).items():
            rec = {
                "status": sec["status"],
                "words": int(sec["words"]),
                "candidates": int(sec.get("candidates", 0)),
            }
            if sec["status"] == STATUS_OK:
                rec["text"] = sec["text"]
            secs[name] = rec
        out[tag] = secs
    full = Counter(w for w in sections.words(text) if w not in b1_features.STOPWORDS)
    out["full_counts"] = dict(full)
    out["full_words"] = int(sum(full.values()))
    return out


# ----------------------------------------------------------------------------- pass 2


def _key_int(key: str) -> int:
    return int(key, 16)


class CompactBoilerplate:
    """The rolling boilerplate rule of :class:`pts.text.pit.BoilerplateIndex` for a large corpus.

    Documents are added first (``add``); ``finalize`` then keeps only sentences that at least
    ``min_firms`` companies ever used, the only ones that can be boilerplate at any date, and
    answers ``strip`` exactly as the reference index would. Adding a later document cannot change
    an answer at an earlier ``asof`` because the window ends at ``asof``."""

    def __init__(self, min_firms: int = 5, lookback_days: int = 3 * 365):
        self.min_firms = min_firms
        self.lookback_days = lookback_days
        self._groups: dict[tuple, int] = {}
        self._keys: list[np.ndarray] = []
        self._meta: list[tuple[int, int, int]] = []  # (group id, firm, time ns) per document
        self._index: dict[tuple[int, int], tuple[list, list]] | None = None

    def add(self, group: tuple, firm: int, available, text: str) -> None:
        if self._index is not None:
            raise RuntimeError("add after finalize")
        gid = self._groups.setdefault(group, len(self._groups))
        keys = {measures.sentence_key(s) for s in measures.sentences(text)}
        self._keys.append(np.fromiter((_key_int(k) for k in keys), dtype=np.uint64, count=len(keys)))
        self._meta.append((gid, int(firm), _ts(available).value))

    def finalize(self) -> None:
        n = [len(k) for k in self._keys]
        keys = np.concatenate(self._keys) if self._keys else np.zeros(0, np.uint64)
        meta = np.asarray(self._meta, dtype=np.int64).reshape(-1, 3)
        doc = np.repeat(np.arange(len(n)), n)
        gid, firm, t = (meta[doc, i] if len(doc) else np.zeros(0, np.int64) for i in range(3))
        # distinct companies per (group, key) over the whole corpus
        order = np.lexsort((firm, keys, gid))
        g_s, k_s, f_s = gid[order], keys[order], firm[order]
        new_pair = np.ones(len(order), bool)
        new_pair[1:] = (g_s[1:] != g_s[:-1]) | (k_s[1:] != k_s[:-1])
        new_firm = new_pair.copy()
        new_firm[1:] |= f_s[1:] != f_s[:-1]
        pair_id = np.cumsum(new_pair) - 1
        firms_per_pair = np.bincount(pair_id, weights=new_firm.astype(float)) if len(order) else np.zeros(0)
        keep = firms_per_pair[pair_id] >= self.min_firms
        idx: dict[tuple[int, int], tuple[list, list]] = {}
        sel = order[keep]
        sel = sel[np.lexsort((t[sel],))]
        for g, k, f, tt in zip(gid[sel], keys[sel], firm[sel], t[sel], strict=True):
            times, firms = idx.setdefault((int(g), int(k)), ([], []))
            times.append(int(tt))
            firms.append(int(f))
        self._index = idx
        self._keys, self._meta = [], []

    @property
    def candidate_sentences(self) -> int:
        return len(self._index or {})

    def is_boilerplate(self, group: tuple, key: str, asof) -> bool:
        gid = self._groups.get(group)
        ev = None if gid is None else self._index.get((gid, _key_int(key)))
        if ev is None:
            return False
        lo, hi, _inc = _bounds(_ts(asof), "rolling", self.lookback_days)
        times, firms = ev
        j = bisect.bisect_right(times, hi.value)
        i = bisect.bisect_right(times, lo.value)
        return len(set(firms[i:j])) >= self.min_firms

    def strip(self, group: tuple, text: str, asof) -> tuple[str, float]:
        if self._index is None:
            raise RuntimeError("finalize before strip")
        sents = measures.sentences(text)
        if not sents:
            return "", 0.0
        keep = [s for s in sents if not self.is_boilerplate(group, measures.sentence_key(s), asof)]
        return " ".join(keep), 1.0 - len(keep) / len(sents)


class QuarterDocFreq:
    """Document frequencies by calendar quarter of availability, kept per group. A filing that
    becomes available in quarter q is weighted with the documents of quarters q-12 .. q-1 only
    (whole quarters strictly before its own, so nothing filed the same day or later counts)."""

    def __init__(self, lookback_quarters: int = 12):
        self.lookback = lookback_quarters
        self._df: dict[tuple, Counter] = defaultdict(Counter)
        self._n: Counter = Counter()
        self._cache: dict[tuple, tuple[Counter, int]] = {}

    def add(self, group: tuple, available, text: str) -> None:
        q = pd.Period(_ts(available), "Q")
        self._df[(group, q)].update({w for w in sections.words(text) if w not in b1_features.STOPWORDS})
        self._n[(group, q)] += 1
        self._cache.clear()

    def known(self, group: tuple, asof) -> tuple[Counter, int]:
        q = pd.Period(_ts(asof), "Q")
        hit = self._cache.get((group, q))
        if hit is None:
            df, n = Counter(), 0
            for k in range(1, self.lookback + 1):
                df.update(self._df.get((group, q - k), Counter()))
                n += self._n.get((group, q - k), 0)
            hit = self._cache[(group, q)] = (df, n)
        return hit

    def vectors(self, group: tuple, asof, current: str, prior: str):
        df, n = self.known(group, asof)
        if n == 0:
            return None

        def vec(text: str) -> Counter:
            tf = Counter(w for w in sections.words(text) if w not in b1_features.STOPWORDS)
            return Counter({w: c * (math.log((1 + n) / (1 + df.get(w, 0))) + 1.0) for w, c in tf.items()})

        return vec(current), vec(prior)


# ----------------------------------------------------------------------------- pass 3


def section_groups(base_form: str) -> tuple[str, ...]:
    return b1_features.SIM_SECTIONS.get(base_form, ())


def build_corpora(
    meta: pd.DataFrame, load: Callable[[int, str], dict | None], log: Callable[[str], None] = print
) -> dict:
    """Pass 2 over every parsed original filing: boilerplate indices for both parser versions,
    a retrospective (whole-corpus) boilerplate set for the point-in-time comparison, and
    quarterly document frequencies. ``meta`` needs cik, accession, base_form, available."""
    bp = {tag: CompactBoilerplate() for tag in PARSERS}
    retro: dict[tuple, dict[int, set]] = defaultdict(lambda: defaultdict(set))
    dfq = QuarterDocFreq()
    for i, r in enumerate(meta.itertuples(index=False), 1):
        rec = load(int(r.cik), r.accession)
        if rec is None:
            continue
        for tag in PARSERS:
            for name, sec in rec.get(tag, {}).items():
                if sec.get("status") != STATUS_OK or name not in section_groups(r.base_form):
                    continue
                bp[tag].add((r.base_form, name), r.cik, r.available, sec["text"])
                if tag == "v3":
                    dfq.add((r.base_form, name), r.available, sec["text"])
                    for k in {measures.sentence_key(s) for s in measures.sentences(sec["text"])}:
                        retro[(r.base_form, name)][_key_int(k)].add(int(r.cik))
        if i % 2000 == 0:
            log(f"  corpus pass: {i}/{len(meta)} filings")
    for b in bp.values():
        b.finalize()
    retro_sets = {g: {k for k, f in d.items() if len(f) >= 5} for g, d in retro.items()}
    return {"bp": bp, "retro": retro_sets, "dfq": dfq}


def _strip_retro(keys: set[int], text: str) -> str:
    return " ".join(s for s in measures.sentences(text) if _key_int(measures.sentence_key(s)) not in keys)


def pair_rows(meta: pd.DataFrame, load: Callable[[int, str], dict | None], corpora: dict) -> pd.DataFrame:
    """One row per (original filing, similarity section) with the reason when no measure exists.

    ``meta``: cik, accession, base_form, available, prior (accession or None). Both texts of a
    pair are stripped with the corpus as of the current filing's availability time."""
    bp, retro, dfq = corpora["bp"], corpora["retro"], corpora["dfq"]
    rows = []
    cache: dict[str, dict | None] = {}

    def get(cik: int, acc: str) -> dict | None:
        if acc not in cache:
            if len(cache) > 64:
                cache.clear()
            cache[acc] = load(cik, acc)
        return cache[acc]

    for r in meta.sort_values(["cik", "available"]).itertuples(index=False):
        cur = get(int(r.cik), r.accession)
        prior_acc = r.prior if isinstance(r.prior, str) else None
        prior = get(int(r.cik), prior_acc) if prior_acc else None
        for name in section_groups(r.base_form):
            row = {
                "cik": int(r.cik),
                "accession": r.accession,
                "prior_accession": prior_acc,
                "base_form": r.base_form,
                "section": name,
            }
            cs = (cur or {}).get("v3", {}).get(name, {})
            ps = (prior or {}).get("v3", {}).get(name, {})
            row["status_current"] = cs.get("status", "not_parsed")
            row["status_prior"] = ps.get("status", "not_parsed") if prior_acc else "no_prior"
            if cur is None:
                row["reason"] = "not_parsed"
            elif not prior_acc:
                row["reason"] = "no_comparable_prior"
            elif prior is None:
                row["reason"] = "prior_not_parsed"
            elif cs.get("status") != STATUS_OK:
                row["reason"] = "section_missing_current"
            elif ps.get("status") != STATUS_OK:
                row["reason"] = "section_missing_prior"
            else:
                row["reason"] = "ok"
            if row["reason"] == "ok":
                g = (r.base_form, name)
                c_txt, c_bp = bp["v3"].strip(g, cs["text"], r.available)
                p_txt, p_bp = bp["v3"].strip(g, ps["text"], r.available)
                m = b1_features.pair_measures(c_txt, p_txt, dfq.vectors(g, r.available, c_txt, p_txt))
                row.update(m)
                row["boilerplate_share_current"] = c_bp
                row["boilerplate_share_prior"] = p_bp
                raw = measures.change_measures(cs["text"], ps["text"])
                row["new_share_no_boilerplate_removal"] = raw["new_share"]
                rk = retro.get(g, set())
                rc, rp = _strip_retro(rk, cs["text"]), _strip_retro(rk, ps["text"])
                row["cosine_nostop_retrospective"] = b1_features.cosine_nostop(rc, rp)
                row["new_share_retrospective"] = measures.change_measures(rc, rp)["new_share"]
                c2 = cur.get("v2", {}).get(name, {})
                p2 = prior.get("v2", {}).get(name, {})
                if c2.get("status") == STATUS_OK and p2.get("status") == STATUS_OK:
                    c2t, _ = bp["v2"].strip(g, c2["text"], r.available)
                    p2t, _ = bp["v2"].strip(g, p2["text"], r.available)
                    row["cosine_nostop_v2"] = b1_features.cosine_nostop(c2t, p2t)
                    row["new_share_v2"] = measures.change_measures(c2t, p2t)["new_share"]
            rows.append(row)
    return pd.DataFrame(rows)


def full_document_cosine(meta: pd.DataFrame, load: Callable[[int, str], dict | None]) -> pd.Series:
    """Stop-word-free cosine of whole filings against their prior (no boilerplate removal; the
    whole document was not validated by B-0, disclosed in the pre-registration)."""
    out = {}
    for r in meta.itertuples(index=False):
        prior_acc = r.prior if isinstance(r.prior, str) else None
        if not prior_acc:
            continue
        a, b = load(int(r.cik), r.accession), load(int(r.cik), prior_acc)
        if a is None or b is None or not a.get("full_counts") or not b.get("full_counts"):
            continue
        out[r.accession] = measures.cosine(Counter(a["full_counts"]), Counter(b["full_counts"]))
    return pd.Series(out, dtype=float)


def combined_filing_decisions(orig: pd.DataFrame, cmap: pd.DataFrame) -> pd.DataFrame:
    """For every accession listed under more than one CIK, one row per (accession, cik) candidate
    with the point-in-time facts used to choose between them, the chosen CIK and the rule that
    decided. Only information available at the filing date is used:

    1. ``covered``: the CIK's S&P 500 membership interval covers the filing date (the same
       membership-at-date rule that defines the B-1 universe);
    2. ``n_prior``: the CIK's original filings in the corpus with a filing date strictly before
       this one (the regular filer up to that day; later filings cannot change it);
    3. the lower CIK.
    """
    o = orig.drop_duplicates(subset=["cik", "acc"])
    multi = o["acc"].duplicated(keep=False)
    cols = ["acc", "cik", "filing_date", "covered", "n_prior", "chosen", "decided_by"]
    if not multi.any():
        return pd.DataFrame(columns=cols)
    m = cmap[(cmap["universe"] == "sp500") & cmap["cik"].notna()]
    d = o.loc[multi, ["cik", "acc", "filing_date"]].copy()
    d["filing_date"] = pd.to_datetime(d["filing_date"])

    def covered(r) -> bool:
        g = m[m["cik"].astype(int) == int(r.cik)]
        fd = r.filing_date
        return bool(((g["start"] <= fd) & (g["end"].isna() | (g["end"] >= fd))).any())

    d["covered"] = [covered(r) for r in d.itertuples(index=False)]
    dates = {int(c): np.sort(pd.to_datetime(g["filing_date"]).to_numpy()) for c, g in o.groupby("cik")}
    d["n_prior"] = [
        int(np.searchsorted(dates[int(r.cik)], np.datetime64(r.filing_date), side="left"))
        for r in d.itertuples(index=False)
    ]
    d = d.sort_values(["acc", "covered", "n_prior", "cik"], ascending=[True, False, False, True])
    first = d.groupby("acc").head(1).set_index("acc")
    d["chosen"] = d["acc"].map(first["cik"])

    def rule(g: pd.DataFrame) -> str:
        if g["covered"].nunique() > 1 and g["covered"].iloc[0]:
            top = g[g["covered"]]
            if len(top) == 1:
                return "membership"
            g = top
        else:
            g = g[g["covered"] == g["covered"].iloc[0]]
        if (g["n_prior"] == g["n_prior"].iloc[0]).sum() == 1:
            return "prior_filings"
        return "lower_cik"

    d["decided_by"] = d["acc"].map(d.groupby("acc", sort=False).apply(rule, include_groups=False))
    return d[cols].reset_index(drop=True)


def one_row_per_filing(orig: pd.DataFrame, cmap: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep each original filing once. ``orig`` has cik, acc, filing_date; ``cmap`` the S&P 500
    membership intervals (universe, cik, start, end).

    A combined filing (one document filed for two registrants, e.g. a parent and its subsidiary)
    is listed under both CIKs. Everything downstream keys features by accession, so it is kept
    under one company, chosen by ``combined_filing_decisions`` from information available at the
    filing date only. Exact repeats of a (cik, accession) row are dropped too. Returns the kept
    rows and the dropped (cik, acc, kept_cik, decided_by) rows."""
    o = orig.drop_duplicates(subset=["cik", "acc"])
    dec = combined_filing_decisions(o, cmap)
    if dec.empty:
        return o, pd.DataFrame(columns=["cik", "acc", "kept_cik", "decided_by"])
    drop = dec[dec["cik"] != dec["chosen"]].rename(columns={"chosen": "kept_cik"})
    drop = drop[["cik", "acc", "kept_cik", "decided_by"]].reset_index(drop=True)
    key = pd.MultiIndex.from_frame(o[["cik", "acc"]])
    kept = o[~key.isin(pd.MultiIndex.from_frame(drop[["cik", "acc"]]))]
    return kept, drop


def filing_table(meta: pd.DataFrame, pairs: pd.DataFrame, full: pd.Series) -> pd.DataFrame:
    """One row per original filing with the B-1a and B-1b features and their sensitivities."""
    dup = meta["accession"][meta["accession"].duplicated()]
    if len(dup):
        raise ValueError(f"filing_table needs one row per accession; repeated: {sorted(set(dup))[:5]}")
    ok = pairs[pairs["reason"] == "ok"]
    base = meta.set_index("accession")
    out = base.copy()
    for value, col in (
        ("cosine_nostop", "sim"),
        ("cosine_raw", "sim_raw_tf"),
        ("cosine_tfidf", "sim_tfidf"),
        ("cosine_nostop_v2", "sim_v2"),
        ("cosine_nostop_retrospective", "sim_retrospective"),
    ):
        if value in ok and ok[value].notna().any():
            fs = b1_features.filing_similarity(ok.dropna(subset=[value]), value).set_index("accession")
            out[col] = fs[value]
            if col == "sim":
                out["sim_sections_used"] = fs["sections_used"]
        else:
            out[col] = np.nan
    for name in ("mdna", "risk_factors"):
        s = ok[ok["section"] == name].set_index("accession")
        out[f"{name}_cosine_nostop"] = s.get("cosine_nostop")
        out[f"{name}_new_share"] = s.get("new_share")
    rf = ok[(ok["section"] == "risk_factors") & (ok["base_form"] == "10-K")].set_index("accession")
    for value in (
        "new_share",
        "removed_share",
        "new_share_no_boilerplate_removal",
        "new_share_v2",
        "new_share_retrospective",
        "sentences_current",
    ):
        out[f"rf_{value}"] = rf.get(value)
    out["rf_jaccard_distance"] = 1.0 - rf["jaccard"] if "jaccard" in rf else np.nan
    out["full_cosine_nostop"] = full
    return out.reset_index()


def readiness(filings_all: pd.DataFrame, pairs: pd.DataFrame, feats: pd.DataFrame) -> dict:
    """The agreed full-corpus readiness measurements (no new thresholds): coverage by year, form,
    section and industry, boilerplate scale, point-in-time versus retrospective measures,
    missingness reasons, distributions and extremes, year-over-year rank stability."""
    out: dict = {}
    orig = filings_all[~filings_all["is_amendment"]]
    out["filings"] = {
        "listed": len(filings_all),
        "originals": len(orig),
        "amendments_counted_not_used": int(filings_all["is_amendment"].sum()),
        "fetch_status": filings_all["fetch"].value_counts().to_dict(),
    }
    p = pairs.copy()
    p["year"] = pd.to_datetime(p["accession"].map(feats.set_index("accession")["filing_date"])).dt.year
    out["pair_reasons"] = {
        f"{f}:{s}": g["reason"].value_counts().to_dict() for (f, s), g in p.groupby(["base_form", "section"])
    }
    out["pair_coverage_by_year"] = {
        f"{f}:{s}": {int(y): round(float((gy["reason"] == "ok").mean()), 4) for y, gy in g.groupby("year")}
        for (f, s), g in p.groupby(["base_form", "section"])
    }
    f = feats.copy()
    f["year"] = pd.to_datetime(f["filing_date"]).dt.year
    out["feature_coverage_by_year"] = {
        col: {
            f"{form}:{int(y)}": round(float(g[col].notna().mean()), 4)
            for (form, y), g in f.groupby(["base_form", "year"])
        }
        for col in ("sim", "rf_new_share", "sim_tfidf", "sim_v2", "full_cosine_nostop")
    }
    if "division" in f:
        out["feature_coverage_by_division"] = {
            str(d): {"filings": len(g), "sim": round(float(g["sim"].notna().mean()), 4)}
            for d, g in f.groupby(f["division"].fillna("unknown"))
        }
    ok = p[p["reason"] == "ok"]
    if not ok.empty:
        out["boilerplate_share_current"] = {
            f"{fm}:{s}": {
                int(y): {
                    "median": round(float(gy["boilerplate_share_current"].median()), 4),
                    "p90": round(float(gy["boilerplate_share_current"].quantile(0.9)), 4),
                }
                for y, gy in g.groupby("year")
            }
            for (fm, s), g in ok.groupby(["base_form", "section"])
        }
        out["pit_vs_retrospective"] = {}
        for a, b in (
            ("cosine_nostop", "cosine_nostop_retrospective"),
            ("new_share", "new_share_retrospective"),
        ):
            q = ok[[a, b, "year", "base_form", "section"]].dropna()
            by_year = {}
            for (fm, s, y), g in q.groupby(["base_form", "section", "year"]):
                if len(g) >= 20:
                    by_year[f"{fm}:{s}:{int(y)}"] = round(float(g[a].rank().corr(g[b].rank())), 4)
            out["pit_vs_retrospective"][a] = {
                "median_rank_corr": round(float(np.median(list(by_year.values()))), 4) if by_year else None,
                "by_cohort": by_year,
                "mean_abs_diff": round(float((q[a] - q[b]).abs().mean()), 5) if len(q) else None,
            }
    dist = {}
    for col in ("sim", "rf_new_share", "sim_tfidf", "sim_v2", "full_cosine_nostop"):
        v = f[col].dropna()
        if v.empty:
            continue
        dist[col] = {
            "n": len(v),
            **{f"p{q}": round(float(v.quantile(q / 100)), 4) for q in (1, 5, 25, 50, 75, 95, 99)},
            "share_at_or_above_0_999": round(float((v >= 0.999).mean()), 4),
            "share_at_or_below_0_001": round(float((v <= 0.001).mean()), 4),
        }
    out["distributions"] = dist
    stab = {}
    for col in ("sim", "rf_new_share"):
        g = f.dropna(subset=[col]).sort_values("filing_date")
        g = g[g["base_form"] == "10-K"].groupby(["cik", "year"])[col].last().unstack()
        corr = {}
        for y in g.columns[1:]:
            pair = g[[y - 1, y]].dropna() if (y - 1) in g.columns else pd.DataFrame()
            if len(pair) >= 30:
                corr[int(y)] = round(float(pair[y - 1].rank().corr(pair[y].rank())), 4)
        stab[col] = {"10-K firm rank correlation with the previous year": corr}
    out["year_over_year_stability"] = stab
    return out


def summarise_counts(values: Iterable[float]) -> dict:
    return measures.summary(values)
