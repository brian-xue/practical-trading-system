"""Hand-checked data fixes (S2-0, plan rev 4 section 6.2).

Two files, both committed because they hold no prices, only ratios, returns and sources:

configs/data/corporate_actions.yaml   verified delisting proceeds, as a return on the last
                                      close, each with a source (8-K, proxy, exchange notice)
configs/data/price_corrections.yaml   price-series fixes, as a factor on the adjusted closes
                                      before a date (an unadjusted split or an old/new share
                                      splice), each with a source

An entry counts only with ``status: verified`` and a non-empty ``source``; ``pending``
entries are listed but not applied, so a desk-check guess never changes a result by itself.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml


def _entries(path: str | Path, key: str) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    data = yaml.safe_load(p.read_text()) or {}
    return list(data.get(key) or [])


def _usable(e: dict) -> bool:
    return e.get("status") == "verified" and bool(str(e.get("source", "")).strip())


def load_corporate_actions(path: str | Path) -> dict[str, dict]:
    """symbol -> {"return": float, "source": str} for verified delisting proceeds."""
    out = {}
    for e in _entries(path, "delistings"):
        if not _usable(e):
            continue
        r = float(e["return"])
        if r < -1:
            raise ValueError(f"{e['symbol']}: a delisting return below -100% is impossible")
        out[str(e["symbol"])] = {"return": r, "source": str(e["source"])}
    return out


def load_price_corrections(path: str | Path) -> list[dict]:
    out = []
    for e in _entries(path, "corrections"):
        if not _usable(e):
            continue
        f = float(e["factor"])
        if not f > 0:
            raise ValueError(f"{e['symbol']}: correction factor must be positive")
        out.append(
            {
                "symbol": str(e["symbol"]),
                "before": pd.Timestamp(e["before"]),
                "factor": f,
                "source": e["source"],
            }
        )
    return out


def apply_price_corrections(close: pd.DataFrame, corrections: list[dict]) -> tuple[pd.DataFrame, list[dict]]:
    """Multiply each symbol's closes on sessions before ``before`` by ``factor``. Returns the
    corrected frame and the corrections actually applied (symbol present in the panel)."""
    out = close.copy()
    applied = []
    for c in corrections:
        if c["symbol"] not in out.columns:
            continue
        m = out.index < c["before"]
        out.loc[m, c["symbol"]] = out.loc[m, c["symbol"]] * c["factor"]
        applied.append({k: (str(v.date()) if isinstance(v, pd.Timestamp) else v) for k, v in c.items()})
    return out, applied
