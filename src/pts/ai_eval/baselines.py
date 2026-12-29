"""Deterministic baselines: the cheapest thing an AI tier has to beat.

X1: on real filings the baseline is the SEC XBRL "companyfacts" value for each tagged field (built
by ``experiments/ai/x1/build_dataset.py`` on the owner's machine). It cannot read guidance,
customer concentration or going-concern language, so those fields score as abstentions. On the
synthetic fixtures a regex parser plays the same part.
X2: the keyword and 8-K item-code rule in ``synthetic.rule_flag`` (real version in
``experiments/ai/x2/rules.yaml``).
"""

from __future__ import annotations

import json
import re

_UNIT = {"in thousands": "USD_thousands", "in millions": "USD_millions"}


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def regex_x1(doc: str, field_ids: list[str]) -> str:
    unit = next((u for p, u in _UNIT.items() if p in doc), None)
    per = re.search(r"Q(\d) FY(\d{4})", doc)
    period = f"Q{per.group(1)}FY{per.group(2)}" if per else None

    def row(label):
        m = re.search(rf"^{re.escape(label)}\s+(-?[\d,\.]+)", doc, re.M)
        return (_num(m.group(1)), m.group(0).strip()) if m else (None, None)

    found = {}
    for fid, label in (("revenue", "Total revenue"), ("net_income", "Net income (loss)")):
        v, q = row(label)
        found[fid] = (v, unit, period, q)
    m = re.search(r"Diluted earnings per share\s+(-?[\d\.]+)", doc)
    found["diluted_eps"] = (float(m.group(1)), "USD", period, m.group(0)) if m else (None,) * 4
    m = re.search(r"Net cash provided by operating activities (-?[\d,]+)", doc)
    found["operating_cash_flow"] = (_num(m.group(1)), unit, period, m.group(0)) if m else (None,) * 4
    m = re.search(r"([\d,]+) shares of common stock were outstanding", doc)
    found["shares_outstanding"] = (_num(m.group(1)), "shares", None, m.group(0)) if m else (None,) * 4
    found["fiscal_period"] = (period, None, None, per.group(0) if per else None)
    fields = {}
    for f in field_ids:
        v, u, p, q = found.get(f, (None, None, None, None))
        fields[f] = (
            {"status": "found", "value": v, "unit": u, "period": p, "quote": q}
            if v is not None
            else {"status": "not_stated", "value": None, "unit": None, "period": None, "quote": None}
        )
    return json.dumps({"fields": fields})
