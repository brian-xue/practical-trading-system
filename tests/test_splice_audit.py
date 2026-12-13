"""H-7 price-identity audit: real jumps, split-explained gaps and splices."""

import numpy as np
import pandas as pd

from pts.data.splice_audit import classify_jumps, find_jumps, split_like


def test_split_like():
    assert split_like(10.0) and split_like(0.1) and split_like(1.5) and split_like(1.97)
    assert not split_like(1.0) and not split_like(1.3) and not split_like(0.07) and not split_like(6.5)


def test_classify_jumps():
    idx = pd.bdate_range("2023-01-02", periods=60)
    real = np.r_[np.full(30, 10.0), np.full(30, 4.0)]  # real -60% crash
    splice = np.r_[np.full(30, 50.0), np.full(30, 7.5)]  # another company's prices from day 30
    split = np.r_[np.full(30, 20.0), np.full(30, 8.0)]  # real -60%, with a 1-for-10 reverse split
    close = pd.DataFrame({"REAL": real, "SPLC": splice, "ADJ": split, "NOFTD": real}, index=idx)
    jumps = find_jumps(close)
    assert set(jumps["key"]) == {"REAL", "SPLC", "ADJ", "NOFTD"}
    assert (jumps["session"] == idx[30]).all()
    rows = []
    for d in (idx[25], idx[35]):
        late = d > idx[30]
        rows += [
            {"settlement_date": d, "cusip": "C_REAL", "price": 4.0 if late else 10.0},
            {"settlement_date": d, "cusip": "C_SPLC", "price": 49.0 if late else 50.0},  # true co. flat
            {"settlement_date": d, "cusip": "C_ADJ", "price": 80.0 if late else 20.0},  # unadjusted price
        ]
    ftd = pd.DataFrame(rows)
    ck = pd.DataFrame({"cusip": ["C_REAL", "C_SPLC", "C_ADJ"], "key": ["REAL", "SPLC", "ADJ"]})
    out = classify_jumps(jumps, close, ftd, ck).set_index("key")["status"]
    assert out.to_dict() == {"REAL": "confirmed", "SPLC": "suspect", "ADJ": "split", "NOFTD": "unverified"}
