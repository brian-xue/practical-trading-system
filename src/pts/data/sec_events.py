"""What SEC filings say happened when a stock's price series ends (Stage 2, S2-0).

The Stage 1 audit sorted endings into classes from the price path alone (pts.data.delisting).
Brian's rule for Stage 2 (plan rev 4, section 6.2) puts sources in this order:

    1. verified corporate-action proceeds (cash or stock paid in a merger, plan
       distributions in a bankruptcy), recorded by hand with their source in
       configs/data/corporate_actions.yaml
    2. SEC-based classification: the company's own filings around the last trading day
       (8-K items 1.03 bankruptcy, 2.01 completed acquisition, 5.01 change in control,
       3.01 listing notice; Form 25 delisting; Form 15 deregistration; merger proxies and
       tender offers)
    3. the price-path heuristic, only where neither of the above gives an outcome

Every delisting return carries ``basis`` and ``imputed`` so results can report how much
rests on assumed returns. This module is pure parsing and rules; network calls live in
scripts/s2_0_delisting_sec.py. The rules were written before any SEC result was seen.
"""

from __future__ import annotations

import html
import re
from collections import Counter

import numpy as np
import pandas as pd

SEC_CLASSES = (
    "sec_merger",  # completed acquisition or merger
    "sec_bankruptcy",  # 8-K item 1.03
    "sec_listing_failure",  # 8-K item 3.01 without merger evidence
    "sec_deregistered",  # Form 15 / Form 25 without merger, bankruptcy or listing notice
    "sec_no_evidence",  # company found, nothing relevant filed near the end
    "unmapped",  # no company (CIK) found for the ticker
)

# Windows around the last trading day, in calendar days (fixed before any result was seen)
CLOSING_WINDOW = (-10, 30)  # 8-K reporting the closing of a merger, Form 25, Form 15
DEAL_WINDOW = (-400, 0)  # merger proxy, tender offer, S-4 before the end
DISTRESS_WINDOW = (-400, 60)  # 8-K 1.03 or 3.01

MERGER_DOC_FORMS = (
    "DEFM14A",
    "DEFM14C",
    "PREM14A",
    "PREM14C",
    "SC TO-T",
    "SC 14D9",
    "SC TO-T/A",
    "SC 14D9/A",
    "S-4",
    "425",
    "SC 13E3",
)
DELIST_FORMS = ("25", "25-NSE")
DEREG_FORMS = ("15-12B", "15-12G", "15-15D", "15")

SUBMISSION_KEYS = ("accessionNumber", "filingDate", "acceptanceDateTime", "form", "items", "primaryDocument")


def submissions_frame(objs: list[dict]) -> pd.DataFrame:
    """All filings from a company's submissions JSON and its extra files, with the primary
    document name (needed to read an 8-K's text)."""
    frames = []
    for obj in objs:
        cols = obj["filings"]["recent"] if "filings" in obj else obj
        n = len(cols.get("accessionNumber", []))
        frames.append(pd.DataFrame({k: list(cols.get(k, [None] * n)) for k in SUBMISSION_KEYS}))
    if not frames:
        return pd.DataFrame(columns=[*SUBMISSION_KEYS, "filing_date", "item_list"])
    f = pd.concat(frames, ignore_index=True).drop_duplicates("accessionNumber")
    f["filing_date"] = pd.to_datetime(f["filingDate"], errors="coerce")
    f["item_list"] = (
        f["items"].fillna("").astype(str).map(lambda s: [x.strip() for x in s.split(",") if x.strip()])
    )
    return f.sort_values("filing_date").reset_index(drop=True)


def _in(f: pd.DataFrame, last: pd.Timestamp, window: tuple[int, int]) -> pd.DataFrame:
    lo, hi = last + pd.Timedelta(days=window[0]), last + pd.Timedelta(days=window[1])
    return f[(f["filing_date"] >= lo) & (f["filing_date"] <= hi)]


def _has_item(f: pd.DataFrame, item: str) -> pd.DataFrame:
    is8k = f["form"].astype(str).str.startswith("8-K")
    return f[is8k & f["item_list"].map(lambda xs: item in xs)]


def _evidence(rows: pd.DataFrame) -> list[dict]:
    return [
        {
            "form": str(r.form),
            "filing_date": str(pd.Timestamp(r.filing_date).date()),
            "items": ",".join(r.item_list),
            "accession": str(r.accessionNumber),
        }
        for r in rows.itertuples(index=False)
    ]


def classify_sec_ending(filings: pd.DataFrame | None, last_session: pd.Timestamp) -> dict:
    """SEC class of one ending, with the filings that decided it.

    Order: bankruptcy first when an 8-K item 1.03 was filed in the distress window up to the
    closing filing (a sale or plan out of Chapter 11 also files items 2.01 and 5.01, but old
    shares are usually cancelled; S2-0 run, e.g. Casa Systems 2024), then merger (a closing
    8-K with item 2.01 or 5.01, or a Form 25/15 near the end with a merger proxy or tender
    offer in the year before), then listing failure (8-K 3.01), then deregistration (Form
    25/15 alone), else no evidence."""
    if filings is None:
        return {"sec_class": "unmapped", "evidence": [], "closing_8k": None}
    last = pd.Timestamp(last_session)
    near = _in(filings, last, CLOSING_WINDOW)
    closing = pd.concat([_has_item(near, "2.01"), _has_item(near, "5.01")]).drop_duplicates("accessionNumber")
    deal_docs = _in(filings, last, DEAL_WINDOW)
    deal_docs = deal_docs[deal_docs["form"].isin(MERGER_DOC_FORMS)]
    delist = near[near["form"].isin(DELIST_FORMS + DEREG_FORMS)]
    distress = _in(filings, last, DISTRESS_WINDOW)
    bankrupt = _has_item(distress, "1.03")
    notice = _has_item(distress, "3.01")

    if len(bankrupt) and len(closing):
        last_close_filing = closing["filing_date"].max()
        if (bankrupt["filing_date"] <= last_close_filing).any():
            ev = pd.concat([bankrupt.tail(2), closing]).drop_duplicates("accessionNumber")
            return {"sec_class": "sec_bankruptcy", "evidence": _evidence(ev), "closing_8k": None}
    if len(closing) or (len(delist) and len(deal_docs)):
        ev = pd.concat([closing, delist, deal_docs.tail(3)]).drop_duplicates("accessionNumber")
        first_close = closing.sort_values("filing_date").iloc[0] if len(closing) else None
        return {
            "sec_class": "sec_merger",
            "evidence": _evidence(ev),
            "closing_8k": None
            if first_close is None
            else {
                "accession": str(first_close.accessionNumber),
                "primary_document": first_close.primaryDocument,
            },
        }
    if len(bankrupt):
        return {"sec_class": "sec_bankruptcy", "evidence": _evidence(bankrupt.tail(3)), "closing_8k": None}
    if len(notice):
        return {
            "sec_class": "sec_listing_failure",
            "evidence": _evidence(pd.concat([notice.tail(3), delist])),
            "closing_8k": None,
        }
    if len(delist):
        return {"sec_class": "sec_deregistered", "evidence": _evidence(delist), "closing_8k": None}
    return {"sec_class": "sec_no_evidence", "evidence": [], "closing_8k": None}


# A price in a sentence about cash paid per share, e.g. "the right to receive $12.50 in cash",
# "$4.25 per share in cash", "cash consideration of $7.00 per share".
_CASH_PATTERNS = (
    r"right to receive[^.$]{0,80}?\$\s?(\d{1,4}(?:,\d{3})*(?:\.\d{1,4})?)[^.]{0,40}?\bin cash",
    r"\$\s?(\d{1,4}(?:,\d{3})*(?:\.\d{1,4})?)\s+per\s+(?:share|Share)[^.]{0,30}?\bin cash",
    r"\$\s?(\d{1,4}(?:,\d{3})*(?:\.\d{1,4})?)\s+in cash[^.]{0,30}?\bper\s+(?:share|Share)",
    r"cash consideration of \$\s?(\d{1,4}(?:,\d{3})*(?:\.\d{1,4})?)\s+per",
)
_STOCK_WORDS = re.compile(
    r"(?:shares? of (?:common stock|Parent|parent)[^.]{0,40}(?:exchange ratio|for each))|exchange ratio", re.I
)


def html_to_text(raw: str | bytes) -> str:
    s = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else raw
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse_cash_consideration(text: str) -> dict:
    """Cash per share named in a merger filing's text. Returns the most frequent price
    found, how often each price appeared, and whether stock consideration is also
    mentioned (then cash alone does not value the deal)."""
    found: list[float] = []
    for pat in _CASH_PATTERNS:
        for m in re.finditer(pat, text, flags=re.I):
            try:
                v = float(m.group(1).replace(",", ""))
            except ValueError:
                continue
            if 0 < v < 10000:
                found.append(v)
    counts = Counter(found)
    price = counts.most_common(1)[0][0] if counts else None
    unique = len(counts) == 1
    return {
        "cash_per_share": price,
        "candidates": {str(k): v for k, v in sorted(counts.items())},
        "unique": unique,
        "stock_component": bool(_STOCK_WORDS.search(text)),
    }


# ----------------------------------------------------------------------------- returns
# Heuristic returns by class (pts.data.delisting.SCENARIOS) are used only where the outcome
# is unavailable. SEC classes reuse them: bankruptcy and listing failure are distress-like.
SEC_TO_HEURISTIC = {"sec_bankruptcy": "distress_like", "sec_listing_failure": "distress_like"}
CASH_SANITY = 0.5  # a parsed cash price more than 50% from the last close is not trusted


def resolve_returns(
    endings: pd.DataFrame,
    sec: pd.DataFrame,
    scenario: dict[str, float],
    close_raw: pd.DataFrame,
    verified: dict[str, dict] | None = None,
) -> pd.DataFrame:
    """One delisting return per ending, in Brian's order of sources.

    endings   pts.data.delisting.classify_endings output (symbol, last_session, cls, ...)
    sec       symbol, sec_class, cash_per_share, cash_unique, stock_component
    scenario  heuristic return by price-path class (e.g. delisting.SCENARIOS["primary"])
    verified  symbol -> {"return": float, "source": str} from configs/data/corporate_actions.yaml

    Returns symbol, return, basis, imputed, cls, sec_class. ``basis``:
        verified            corporate_actions.yaml (hand-checked, with a source)
        sec_cash            cash per share from the closing 8-K, within 50% of the last close
        sec_merger_close    merger confirmed by SEC filings, no usable cash price: last close
                            (0%), imputed
        sec_distress        bankruptcy or listing failure confirmed by SEC filings; the loss
                            itself is the heuristic distress return, imputed
        heuristic           price-path class only, imputed
        none                still trading, provider gap or ticker change: no delisting return
    """
    verified = verified or {}
    s = sec.set_index("symbol") if len(sec) else pd.DataFrame()
    rows = []
    for e in endings.itertuples(index=False):
        sym, cls = e.symbol, e.cls
        sc = s.loc[sym] if sym in s.index else None
        sec_class = sc["sec_class"] if sc is not None else "unmapped"
        if cls in ("still_trading", "provider_gap", "ticker_change"):
            rows.append((sym, 0.0, "none", False, cls, sec_class))
            continue
        if sym in verified:
            rows.append((sym, float(verified[sym]["return"]), "verified", False, cls, sec_class))
            continue
        if sec_class == "sec_merger":
            cash = sc.get("cash_per_share") if sc is not None else None
            last_close = float(close_raw.at[e.last_session, sym]) if sym in close_raw.columns else np.nan
            ok = (
                cash is not None
                and np.isfinite(cash)
                and bool(sc.get("cash_unique"))
                and not bool(sc.get("stock_component"))
                and np.isfinite(last_close)
                and last_close > 0
                and abs(cash / last_close - 1) <= CASH_SANITY
            )
            if ok:
                rows.append((sym, float(cash / last_close - 1), "sec_cash", False, cls, sec_class))
            else:
                rows.append((sym, 0.0, "sec_merger_close", True, cls, sec_class))
            continue
        if sec_class in SEC_TO_HEURISTIC:
            r = float(scenario.get(SEC_TO_HEURISTIC[sec_class], 0.0))
            rows.append((sym, r, "sec_distress", True, cls, sec_class))
            continue
        rows.append((sym, float(scenario.get(cls, 0.0)), "heuristic", True, cls, sec_class))
    return pd.DataFrame(rows, columns=["symbol", "return", "basis", "imputed", "cls", "sec_class"])
