"""Which periodic filings exist, where their documents are, and an immutable raw store.

The filing list comes from the SEC submissions JSON (``pts.data.sec_events.submissions_frame``),
which carries each filing's accession number, form type, filing date, acceptance time and
primary document name. A primary document is fetched once from the EDGAR archive and kept
gzipped under ``<root>/<cik>/<accession>.<ext>.gz``; a manifest line records its URL, size and
SHA-256. A document already in the store is never fetched or written again, and a stored file
whose hash no longer matches its manifest line is an error, not something to repair silently.

Amendments (10-K/A, 10-Q/A) are kept as separate rows with ``is_amendment``: a measure built
for a decision date uses the original filing, and an amendment is a separate, later event.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
BASE_FORMS = {
    "10-K": "10-K",
    "10-K405": "10-K",
    "10-KT": "10-K",
    "10-KSB": "10-K",
    "10-Q": "10-Q",
    "10-QSB": "10-Q",
}
_SAFE_DOC = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]{0,200}")


def periodic_filings(subs: pd.DataFrame) -> pd.DataFrame:
    """10-K and 10-Q filings (and their amendments) from a submissions frame, with the base
    form, an amendment flag and the document extension."""
    form = subs["form"].astype(str)
    base = form.str.replace("/A", "", regex=False).map(BASE_FORMS)
    f = subs[base.notna()].copy()
    f["base_form"] = base[base.notna()]
    f["is_amendment"] = f["form"].astype(str).str.endswith("/A")
    doc = f["primaryDocument"].fillna("").astype(str)
    f["doc_ext"] = doc.str.extract(r"\.([A-Za-z0-9]+)$", expand=False).str.lower().fillna("")
    return f.reset_index(drop=True)


def document_url(cik: int, accession: str, primary: str) -> str:
    """Archive address of a filing's primary document. Only SEC-style names are accepted, so
    a value from a JSON file can never become a path or another host."""
    if not _SAFE_DOC.fullmatch(primary or ""):
        raise ValueError(f"unexpected primary document name {primary!r}")
    acc = str(accession).replace("-", "")
    if not acc.isdigit():
        raise ValueError(f"unexpected accession number {accession!r}")
    return ARCHIVE_URL.format(cik=int(cik), acc=acc, doc=primary)


def prior_comparable(filings: pd.DataFrame) -> pd.Series:
    """For each original filing, the accession of the comparable earlier original filing of the
    same company: the previous 10-K for a 10-K (filed 270-460 days earlier), the 10-Q for the
    same fiscal quarter a year earlier for a 10-Q (filed 300-430 days earlier). Lazy Prices
    (Cohen, Malloy and Nguyen 2020) compares year over year in the same way."""
    out = pd.Series(pd.NA, index=filings.index, dtype="object")
    orig = filings[~filings["is_amendment"]]
    windows = {"10-K": (270, 460), "10-Q": (300, 430)}
    for (_cik, base), g in orig.groupby(["cik", "base_form"]):
        lo, hi = windows[base]
        g = g.sort_values("filing_date")
        dates = g["filing_date"].to_numpy()
        accs = g["accessionNumber"].to_numpy()
        for i, idx in enumerate(g.index):
            best = None
            target = 365
            for j in range(i - 1, -1, -1):
                gap = (dates[i] - dates[j]) / pd.Timedelta(days=1)
                if gap > hi:
                    break
                if gap >= lo and (best is None or abs(gap - target) < best[0]):
                    best = (abs(gap - target), accs[j])
            if best is not None:
                out[idx] = best[1]
    return out


class TextStore:
    """Immutable gzipped store for raw filing documents with a SHA-256 manifest."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.manifest = self.root / "manifest.jsonl"
        self._known: dict[str, dict] | None = None

    def _load(self) -> dict[str, dict]:
        if self._known is None:
            self._known = {}
            if self.manifest.exists():
                for line in self.manifest.read_text().splitlines():
                    if line.strip():
                        rec = json.loads(line)
                        self._known[rec["key"]] = rec
        return self._known

    def path(self, cik: int, accession: str, ext: str) -> Path:
        ext = ext if re.fullmatch(r"[a-z0-9]{1,8}", ext or "") else "bin"
        return self.root / str(int(cik)) / f"{str(accession).replace('-', '')}.{ext}.gz"

    def get(self, cik: int, accession: str, ext: str) -> bytes | None:
        p = self.path(cik, accession, ext)
        if not p.exists():
            return None
        raw = gzip.decompress(p.read_bytes())
        rec = self._load().get(str(p.relative_to(self.root)))
        if rec is not None and hashlib.sha256(raw).hexdigest() != rec["sha256"]:
            raise ValueError(f"stored document {p.name} no longer matches its manifest hash")
        return raw

    def put(self, cik: int, accession: str, ext: str, raw: bytes, url: str) -> dict:
        p = self.path(cik, accession, ext)
        key = str(p.relative_to(self.root))
        known = self._load()
        digest = hashlib.sha256(raw).hexdigest()
        if key in known:
            if known[key]["sha256"] != digest:
                raise ValueError(f"{key} already stored with a different hash; raw data is never replaced")
            return known[key]
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".part")
        tmp.write_bytes(gzip.compress(raw))
        tmp.replace(p)
        rec = {
            "key": key,
            "cik": int(cik),
            "accession": str(accession),
            "url": url,
            "bytes": len(raw),
            "sha256": digest,
            "fetched_at": datetime.now(UTC).isoformat(),
        }
        self.root.mkdir(parents=True, exist_ok=True)
        with self.manifest.open("a") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
        known[key] = rec
        return rec
