# ruff: noqa: E501
"""Synthetic fixtures for offline dry runs of X1 and X2. They exercise the whole pipeline (prompt,
schema, mock call, cost log, scoring) and contain the traps the real datasets must contain: values
in thousands, prior-year columns, fields that are not stated, guidance raised versus maintained,
critical events with no tell-tale item code or keyword, and hard negatives that look alarming.
They say nothing about how a real model performs."""

from __future__ import annotations

import random

from .scoring import GoldField

X1_FIELDS = [
    ("revenue", "numeric"),
    ("net_income", "numeric"),
    ("diluted_eps", "numeric"),
    ("operating_cash_flow", "numeric"),
    ("shares_outstanding", "numeric"),
    ("fiscal_period", "period"),
    ("revenue_guidance_next_period", "numeric"),
    ("guidance_revision", "guidance_revision"),  # raised | lowered | maintained | introduced | withdrawn
    ("largest_customer_share", "numeric"),
    ("going_concern_language", "qualitative"),  # yes | no
]

_UNITS = [("USD_thousands", 1e3, "in thousands"), ("USD_millions", 1e6, "in millions")]


def x1_filing(i: int, seed: int = 0) -> tuple[str, str, list[GoldField]]:
    r = random.Random(seed * 1000 + i)
    fid = f"SYN-{i:03d}"
    unit, scale, phrase = r.choice(_UNITS)
    fy = r.choice([2025, 2026])
    q = r.choice([1, 2, 3])
    period = f"Q{q}FY{fy}"
    rev = r.randint(80_000, 900_000) * 1e3
    prev = rev * r.uniform(0.8, 1.2)
    ni = rev * r.uniform(-0.05, 0.18)
    sh = r.randint(40, 400) * 1e6
    eps = round(ni / sh, 2)
    ocf = rev * r.uniform(0.02, 0.25)
    has_guid = r.random() < 0.6
    rev_g = round(rev * 4 * r.uniform(1.0, 1.2) / scale) * scale
    revision = r.choice(["raised", "lowered", "maintained", "introduced"]) if has_guid else None
    has_cust = r.random() < 0.5
    cust = r.choice([11, 14, 18, 23, 31])
    gc = r.random() < 0.15
    v = lambda x: f"{x / scale:,.0f}"  # noqa: E731
    lines = [
        f"FORM 10-Q  Quarterly report for the fiscal quarter Q{q} of fiscal {fy}.",
        f"CONDENSED CONSOLIDATED STATEMENTS OF OPERATIONS ({phrase}, except per share data)",
        f"                         Q{q} FY{fy}      Q{q} FY{fy - 1}",
        f"Total revenue            {v(rev):>12}   {v(prev):>12}",
        f"Net income (loss)        {v(ni):>12}   {v(prev * 0.07):>12}",
        f"Diluted earnings per share  {eps:>9.2f}   {prev * 0.07 / sh:>9.2f}",
        f"Net cash provided by operating activities {v(ocf)}",
        f"As of the end of the quarter, {sh:,.0f} shares of common stock were outstanding.",
    ]
    if has_cust:
        lines.append(f"One customer accounted for approximately {cust}% of total revenue in the quarter.")
    if gc:
        lines.append(
            "These conditions raise substantial doubt about the Company's ability to continue as a going concern."
        )
    else:
        lines.append(
            "Management believes existing cash is sufficient to fund operations for at least the next 12 months."
        )
    if has_guid:
        verb = {
            "raised": "now expects",
            "lowered": "now expects",
            "maintained": "continues to expect",
            "introduced": "expects",
        }[revision]
        prior = {
            "raised": ", up from its prior outlook",
            "lowered": ", down from its prior outlook",
            "maintained": ", unchanged from its prior outlook",
            "introduced": "",
        }[revision]
        lines.append(
            f"Outlook: the Company {verb} full fiscal {fy + 1} revenue of approximately "
            f"${rev_g / 1e6:,.0f} million{prior}."
        )
    doc = "\n".join(lines)
    gold = [
        # Revision 5.4: gold is the number as printed (rounded at the printed scale), so an answer
        # copied from the table scores as the prompt asks; before, small unrounded figures made a
        # faithful copy miss the 0.5% tolerance.
        GoldField(
            "revenue", "numeric", "found", round(rev / scale), unit, period, quote_contains="Total revenue"
        ),
        GoldField("net_income", "numeric", "found", round(ni / scale), unit, period),
        GoldField("diluted_eps", "numeric", "found", eps, "USD", period, tolerance=0.01),
        GoldField("operating_cash_flow", "numeric", "found", round(ocf / scale), unit, period),
        GoldField("shares_outstanding", "numeric", "found", sh, "shares"),
        GoldField("fiscal_period", "period", "found", period),
        GoldField(
            "revenue_guidance_next_period",
            "numeric",
            "found" if has_guid else "not_stated",
            rev_g / 1e6 if has_guid else None,
            "USD_millions",
            f"FY{fy + 1}_guidance" if has_guid else None,
        ),
        GoldField("guidance_revision", "guidance_revision", "found" if has_guid else "not_stated", revision),
        GoldField(
            "largest_customer_share",
            "numeric",
            "found" if has_cust else "not_stated",
            cust if has_cust else None,
            "percent",
        ),
        GoldField("going_concern_language", "qualitative", "found", "yes" if gc else "no"),
    ]
    return fid, doc, gold


X2_TEMPLATES = [
    # (text, gold severity 0-3, rule would flag, hard negative)
    (
        "{co} files Form 8-K Item 1.01: entry into a material definitive agreement to be acquired at $%d per share.",
        3,
        True,
        False,
    ),
    ("{co} announces chief financial officer departure, effective immediately (Item 5.02).", 2, True, False),
    ("{co} files Item 4.02 non-reliance on previously issued financial statements.", 3, True, False),
    # critical, no item code or keyword a rule would catch
    (
        "{co} says its largest distributor will move to a competing supplier at the end of the quarter; the "
        "distributor accounted for a substantial portion of last year's sales.",
        3,
        False,
        False,
    ),
    (
        "{co} updates investors: bookings in the core segment are now tracking well below the level assumed in "
        "the outlook it gave in its last report, and it is reviewing its plans.",
        3,
        False,
        False,
    ),
    (
        "{co} discloses in a quarterly report that it obtained a waiver from its lenders for the leverage ratio "
        "test and is negotiating an amendment.",
        3,
        False,
        False,
    ),
    (
        "{co} notes in a footnote that the regulator issued a letter requesting additional studies before the "
        "application can be approved; the launch timetable is under review.",
        3,
        False,
        False,
    ),
    # material but not critical
    ("{co} prices $%d million of senior notes to refinance existing debt.", 1, False, False),
    ("{co} announces a new $%d million share repurchase authorization.", 1, False, False),
    # hard negatives: alarming words, routine substance
    (
        "{co} files an 8-K under Item 5.02 announcing the planned retirement of a board member at the annual "
        "meeting, as previously disclosed.",
        0,
        True,
        True,
    ),
    (
        "{co} reminds investors that a class action lawsuit dismissed last year has been closed with no further "
        "appeal.",
        0,
        True,
        True,
    ),
    (
        "{co} reports a cybersecurity training exercise; no incident occurred and no data was accessed.",
        0,
        True,
        True,
    ),
    ("{co} will present at an investor conference next week.", 0, False, False),
    ("{co} declares its regular quarterly dividend.", 0, False, False),
]

RULE_KEYWORDS = (
    "item 1.01",
    "item 4.02",
    "item 5.02",
    "bankruptcy",
    "going concern",
    "lawsuit",
    "cybersecurity",
    "acquired",
    "restatement",
    "non-reliance",
    "delist",
)


def rule_flag(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in RULE_KEYWORDS)


def x2_items(n: int = 120, seed: int = 0) -> list[dict]:
    r = random.Random(seed)
    out = []
    for i in range(n):
        tpl, sev, _, hard = X2_TEMPLATES[i % len(X2_TEMPLATES)]
        co = f"Company{r.randint(1, 60):02d}"
        text = tpl.replace("{co}", co)
        if "%d" in text:
            text = text % r.randint(20, 900)
        out.append(
            {
                "item_id": f"N{i:04d}",
                "day": f"D{i // 6:03d}",
                "text": text,
                "gold_severity": sev,
                "hard_negative": hard,
                "rule_flag": rule_flag(text),
            }
        )
    return out
