"""8-K item families for Track C (event information). Free and public: the SEC submissions
JSON lists every 8-K's item numbers, acceptance time and primary document.

Item numbers follow the 2004 8-K rules (effective 2004-08-23); filings before that used an
older numbering and are left out. The families below were fixed before any return was read.
Item 2.02 (results) and 7.01 / 8.01 / 9.01 (Reg FD, other, exhibits) are carried as flags,
because they travel with other items and would confound an event family if ignored.
"""

from __future__ import annotations

import pandas as pd

from pts.data import edgar

NEW_ITEMS_START = pd.Timestamp("2004-08-23")

FAMILIES: dict[str, tuple[str, ...]] = {
    "material_agreement": ("1.01",),
    "agreement_termination": ("1.02",),
    "acquisition_disposition": ("2.01",),
    "new_obligation": ("2.03", "2.04"),
    "restructuring_impairment": ("2.05", "2.06"),
    "listing_or_auditor": ("3.01", "4.01"),
    "non_reliance": ("4.02",),
    "management_change": ("5.02",),
    "bankruptcy": ("1.03",),
}
FLAG_ITEMS = {"earnings": "2.02", "reg_fd": "7.01", "other": "8.01"}


def eightk_events(subs: pd.DataFrame, cik: int) -> pd.DataFrame:
    """One row per 8-K (and 8-K/A, flagged) filed under the 2004 item rules, with family flags,
    the 2.02 / 7.01 / 8.01 flags and the acceptance time as New York wall-clock time."""
    f = subs[subs["form"].astype(str).isin(["8-K", "8-K/A"])].copy()
    f = f[f["filing_date"] >= NEW_ITEMS_START]
    items = f["item_list"]
    out = pd.DataFrame(
        {
            "cik": int(cik),
            "accession": f["accessionNumber"].astype(str),
            "form": f["form"].astype(str),
            "is_amendment": f["form"].astype(str).eq("8-K/A"),
            "filing_date": f["filing_date"],
            "acceptance_raw": f["acceptanceDateTime"].astype(str),
            "primary_document": f["primaryDocument"],
            "items": items.map(lambda xs: ",".join(sorted(xs))),
            "n_items": items.map(len),
            "items_blank": items.map(len).eq(0),
        },
        index=f.index,
    )
    for fam, codes in FAMILIES.items():
        out[fam] = items.map(lambda xs, codes=codes: any(x in codes for x in xs))
    for name, code in FLAG_ITEMS.items():
        out[name] = items.map(lambda xs, code=code: code in xs)
    out["acceptance_local"] = edgar.acceptance_local(out["acceptance_raw"])
    return out.reset_index(drop=True)


def family_of(row: pd.Series) -> list[str]:
    return [fam for fam in FAMILIES if bool(row.get(fam))]
