"""Draw the X1 pilot sample, reproducibly, on the owner's machine (EDGAR is not reachable from the cloud).

  SEC_USER_AGENT="Your Name you@example.com" uv run python experiments/ai/x1_pilot/select_sample.py \
      --out runs/ai/x1_pilot

Revision 5.4 (2026-12-30). The pilot is exploratory and kept apart from the confirmatory X1 dataset:
its pool shares no ticker with experiments/ai/x1/sample_tickers.txt (primary or reserve), it uses its
own seed, and it is written to its own folder. The procedure, all from the seed and the pool:

1. Every pool ticker is checked against the confirmatory list, the Track A names and a list of AI
   infrastructure suppliers; any overlap stops the script.
2. SEC's submissions index gives each candidate's SIC code (grouped into SEC divisions) and fiscal
   year end. Within each familiarity stratum (f, p, u) the candidates are shuffled with the seed and
   PER_STRATUM are taken greedily: a candidate that adds a missing SEC division, or a non-December
   fiscal year while fewer than MIN_NON_DECEMBER are in, goes first. The result must cover at least
   MIN_DIVISIONS divisions and MIN_NON_DECEMBER non-December fiscal years, or the script stops.
3. Going concern is rare, so the sample adds N_GOING_CONCERN companies whose 10-Q or 10-K filed in
   the window contains both "substantial doubt" and "going concern" (SEC full-text search, a past and
   so fixed date range). Blank-check companies (SIC 6770) are left out, because their going-concern
   paragraph is boilerplate. The hit is pinned (TICKER=ACCESSION) so that filing is the one sent.
4. Untaken candidates form the reserve, in seeded order, used by build_dataset.py only when a
   company is dropped (no filing, or its text names a Track A company).

It writes pilot_tickers.txt (the input of x1/build_dataset.py) and sample_manifest.json (seed, pool
hash, metadata, search query, hits hash, picks and coverage). --meta-cache and --gc-cache store what
SEC returned, so a rerun with the same caches draws the same sample with no network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "x1"))

from common_edgar import TRACK_A_EXCLUDED  # noqa: E402


def _x1_build_dataset():
    """x1/build_dataset.py, loaded by its path. A plain ``import build_dataset`` takes whichever
    build_dataset is already in sys.modules or first on the path, and x2 has one too (a test run
    that imported x2's first made the pilot read x2's ticker list)."""
    import importlib.util

    name = "x1_build_dataset_for_pilot"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, HERE.parent / "x1" / "build_dataset.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


SEED = 20270115  # not the confirmatory seed (20270104)
PER_STRATUM = 4
N_GOING_CONCERN = 2
MIN_DIVISIONS = 4
MIN_NON_DECEMBER = 3
STRATA = ("f", "p", "u")
# Suppliers whose filings centre on AI data-centre spending: left out of the pilot as they are left
# out of the confirmatory sample (the Track A contamination rule reaches them through the text).
AI_INFRA = frozenset(
    "NVDA AMD ANET MRVL MU CRWV VRT SMCI CLS COHR LITE DELL HPE ORCL CRDO ALAB INTC TSM ASML AMAT LRCX "
    "KLAC WDC STX PSTG MPWR ETN".split()
)
DISPLAY = re.compile(r"\(([A-Z0-9.\-]+(?:, [A-Z0-9.\-]+)*)\)\s*\(CIK (\d{10})\)")


def read_pool(path: Path) -> list[tuple[str, str]]:
    out = []
    for line in Path(path).read_text().splitlines():
        s = line.split("#", 1)[0].strip()
        if not s:
            continue
        t, fam = s.split()
        if fam not in STRATA:
            raise SystemExit(f"{t}: familiarity must be one of {STRATA}, not {fam!r}")
        out.append((t.upper(), fam))
    return out


def confirmatory_tickers() -> set[str]:
    primary, reserve = _x1_build_dataset().ticker_list(HERE.parent / "x1" / "sample_tickers.txt")
    return {t.partition("=")[0] for t in primary + reserve}


def cached_ticker_map(path: Path) -> dict[str, str]:
    """SEC's ticker -> CIK map, read from ``path`` if present, else fetched once and written there."""
    path = Path(path)
    if path.exists():
        return json.loads(path.read_text())
    tmap = _x1_build_dataset().ticker_map()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(tmap, sort_keys=True))
    return tmap


def confirmatory_ciks(tmap: dict[str, str]) -> set[str]:
    """CIKs of the confirmatory tickers, so another share class of a confirmatory issuer is kept out."""
    return {tmap[t] for t in confirmatory_tickers() if t in tmap}


def excluded() -> set[str]:
    return confirmatory_tickers() | set(TRACK_A_EXCLUDED) | set(AI_INFRA)


def check_pool(pool: list[tuple[str, str]]) -> None:
    names = [t for t, _ in pool]
    dup = sorted({t for t in names if names.count(t) > 1})
    bad = sorted(set(names) & excluded())
    if dup or bad:
        raise SystemExit(f"pool refused: duplicates {dup}, in confirmatory/Track A/AI-infra lists {bad}")


def sic_division(sic) -> str:
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return "unknown"
    for lo, hi, name in (
        (100, 999, "agriculture"),
        (1000, 1499, "mining"),
        (1500, 1799, "construction"),
        (2000, 3999, "manufacturing"),
        (4000, 4999, "transport_utilities"),
        (5000, 5199, "wholesale"),
        (5200, 5999, "retail"),
        (6000, 6799, "finance"),
        (7000, 8999, "services"),
        (9100, 9999, "public"),
    ):
        if lo <= s <= hi:
            return name
    return "unknown"


def fetch_meta(tickers: list[str], source=None) -> dict[str, dict]:
    from common_edgar import get_json

    read = source.json if source else get_json
    tmap = _x1_build_dataset().ticker_map(read)
    out = {}
    for t in tickers:
        if t not in tmap:
            out[t] = {"cik": None}
            continue
        sub = read(f"https://data.sec.gov/submissions/CIK{tmap[t]}.json")
        out[t] = {
            "cik": tmap[t],
            "name": sub.get("name"),
            "sic": sub.get("sic"),
            "sic_description": sub.get("sicDescription"),
            "fiscal_year_end": sub.get("fiscalYearEnd"),
        }
    return out


def gc_query(start: str, end: str, offset: int = 0) -> str:
    q = urllib.parse.quote('"substantial doubt" "going concern"')
    return (
        f"https://efts.sec.gov/LATEST/search-index?q={q}&forms=10-Q,10-K&dateRange=custom"
        f"&startdt={start}&enddt={end}&from={offset}"
    )


def parse_gc_hits(payload: dict) -> list[dict]:
    """SEC full-text search hits -> [{ticker, cik, accession, form, filed}], one row per ticker."""
    rows = []
    for h in payload.get("hits", {}).get("hits", []):
        src = h.get("_source", {})
        form = src.get("form") or src.get("root_form")
        if form not in ("10-Q", "10-K"):
            continue
        acc = src.get("adsh") or h.get("_id", "").split(":")[0]
        for dn in src.get("display_names", []):
            m = DISPLAY.search(dn)
            if not m:
                continue
            for t in m.group(1).split(", "):
                rows.append(
                    {
                        "ticker": t.upper(),
                        "cik": m.group(2),
                        "accession": acc,
                        "form": form,
                        "filed": src.get("file_date"),
                    }
                )
    return rows


def fetch_gc(start: str, end: str, pages: int = 3, *, source=None) -> list[dict]:
    from common_edgar import get_json

    rows = []
    for k in range(pages):
        rows += parse_gc_hits((source.json if source else get_json)(gc_query(start, end, 100 * k)))
    return rows


def non_december(company: dict) -> bool:
    from datetime import datetime

    fye = str(company.get("fiscal_year_end") or "")
    if len(fye) != 4:
        return False
    try:
        return datetime.strptime("2000" + fye, "%Y%m%d").month != 12
    except ValueError:
        return False


def _better(c: str, meta: dict, picked: list[str]) -> bool:
    divs = {sic_division(meta[p].get("sic")) for p in picked}
    non_dec = sum(non_december(meta[p]) for p in picked)
    new_div = sic_division(meta[c].get("sic")) not in (divs | {"unknown"})
    needs_fy = non_dec < MIN_NON_DECEMBER and non_december(meta[c])
    return new_div or needs_fy


def _cik(meta: dict, t: str, fallback=None):
    c = meta.get(t, {}).get("cik") or fallback
    return str(c).zfill(10) if c else None


def select(
    pool: list[tuple[str, str]],
    meta: dict[str, dict],
    gc_rows: list[dict],
    seed: int = SEED,
    *,
    per_stratum: int = PER_STRATUM,
    n_gc: int = N_GOING_CONCERN,
    exclude_ciks: frozenset[str] | set[str] = frozenset(),
) -> dict:
    """Revision 5.5: one company is one issuer. Tickers of one issuer (share classes, warrants,
    units) share a CIK, so candidates are de-duplicated by CIK, going-concern hits also by filing
    accession, and a CIK of the confirmatory sample (``exclude_ciks``) is never picked. The quotas
    are checked on the de-duplicated picks, and ``check_built`` checks them again on what
    build_dataset.py actually kept after its own exclusions and reserve substitutions."""
    check_pool(pool)
    blocked = {str(c).zfill(10) for c in exclude_ciks}
    rng = random.Random(seed)
    dropped = []
    first_of: dict[str, str] = {}
    for t, _f in sorted(pool):
        c = _cik(meta, t)
        if not c:
            dropped.append({"ticker": t, "reason": "no_pool_cik"})
            continue
        if c in blocked:
            dropped.append({"ticker": t, "cik": c, "reason": "confirmatory_issuer"})
        elif c in first_of:
            dropped.append({"ticker": t, "cik": c, "reason": f"same_issuer_as_{first_of[c]}"})
        else:
            first_of[c] = t
    usable = set(first_of.values())
    order = {}
    for s in STRATA:
        cand = sorted(t for t, f in pool if f == s and t in usable)
        rng.shuffle(cand)
        order[s] = cand
    picked: list[str] = []
    for _round in range(per_stratum):
        for s in STRATA:
            left = [c for c in order[s] if c not in picked]
            if not left:
                raise SystemExit(f"stratum {s} has fewer than {per_stratum} usable candidates")
            picked.append(next((c for c in left if _better(c, meta, picked)), left[0]))
    divs = sorted({sic_division(meta[p].get("sic")) for p in picked} - {"unknown"})
    non_dec = sorted(p for p in picked if non_december(meta[p]))
    if len(divs) < MIN_DIVISIONS or len(non_dec) < MIN_NON_DECEMBER:
        raise SystemExit(f"quotas not met: divisions {divs}, non-December fiscal years {non_dec}")
    ex = excluded() | {t for t, _ in pool}
    used_ciks = blocked | set(first_of)  # every pool issuer, picked or reserve, stays out of the hits
    seen_cik, seen_acc, gc_cand = set(), set(), []
    for r in sorted(gc_rows, key=lambda r: (r["filed"] or "", r["accession"], r["ticker"])):
        c = _cik(meta, r["ticker"], r.get("cik"))
        if r["ticker"] in ex or not c or c in used_ciks or c in seen_cik or r["accession"] in seen_acc:
            reason = (
                "excluded_ticker"
                if r["ticker"] in ex
                else "missing_cik"
                if not c
                else "excluded_issuer"
                if c in used_ciks
                else "same_issuer_going_concern"
                if c in seen_cik
                else "duplicate_accession"
            )
            dropped.append({**r, "reason": reason})
            continue
        seen_cik.add(c)
        seen_acc.add(r["accession"])
        gc_cand.append(r)
    rng.shuffle(gc_cand)
    gc_pick = []
    for r in gc_cand:
        m = meta.get(r["ticker"], {})
        if str(m.get("sic")) == "6770" or not m.get("cik"):
            dropped.append({**r, "reason": "sic_6770" if str(m.get("sic")) == "6770" else "no_gc_meta"})
            continue
        gc_pick.append(r)
        if len(gc_pick) == n_gc:
            break
    if len(gc_pick) < n_gc:
        raise SystemExit(
            f"only {len(gc_pick)} usable going-concern filings from distinct issuers found; need {n_gc}"
        )
    reserve = []
    for k in range(max(len(v) for v in order.values())):
        for s in STRATA:
            if k < len(order[s]) and order[s][k] not in picked:
                reserve.append(order[s][k])
    fam = dict(pool)
    out = {
        "seed": seed,
        "primary": [f"{r['ticker']}={r['accession']}" for r in gc_pick] + picked,
        "reserve": reserve,
        # Revision 5.6: each reserve's familiarity group, so check_built can recount the strata
        # after a substitution.
        "reserve_familiarity": {t: fam[t] for t in reserve},
        "picks": [
            {
                "ticker": t,
                "cik": _cik(meta, t),
                "familiarity": fam[t],
                "division": sic_division(meta[t].get("sic")),
                "fiscal_year_end": meta[t].get("fiscal_year_end"),
                "case": "routine",
            }
            for t in picked
        ]
        + [
            {
                "ticker": r["ticker"],
                "cik": _cik(meta, r["ticker"], r.get("cik")),
                "familiarity": "u",
                "division": sic_division(meta[r["ticker"]].get("sic")),
                "fiscal_year_end": meta[r["ticker"]].get("fiscal_year_end"),
                "case": "going_concern",
                "accession": r["accession"],
                "filed": r["filed"],
            }
            for r in gc_pick
        ],
        "coverage": {"divisions": divs, "non_december_fiscal_year": non_dec},
        "going_concern_candidates": len(gc_cand),
        "dropped": dropped,
    }
    ciks = [p["cik"] for p in out["picks"]] + [_cik(meta, t) for t in reserve]
    assert len(ciks) == len(set(ciks)), "two picks share an issuer"
    return out


def check_built(sample_dir: Path, items: list[dict], meta: dict, exclude_ciks=frozenset()) -> dict:
    """Revision 5.5: check the quotas and the separation again on the companies build_dataset.py
    kept, after its own exclusions (Track A, no filing, text naming Track A) and reserve
    substitutions. Refuses (SystemExit) a repeated issuer or filing, a confirmatory issuer, too few
    going-concern filings, divisions or non-December fiscal years."""
    manifest = json.loads((Path(sample_dir) / "sample_manifest.json").read_text())
    gc_acc = {p["accession"] for p in manifest["picks"] if p["case"] == "going_concern"}
    periodic = [i for i in items if i["kind"] == "periodic"]
    blocked = {str(c).zfill(10) for c in exclude_ciks}
    ciks = [i.get("cik") or _cik(meta, i["ticker"]) for i in periodic]
    accs = [i["accession"] for i in periodic]
    problems = []
    if None in ciks:
        problems.append("a kept company has no CIK")
    if len(set(ciks)) < len(ciks):
        problems.append(f"repeated issuer {sorted({c for c in ciks if ciks.count(c) > 1})}")
    if len(set(accs)) < len(accs):
        problems.append("repeated filing accession")
    if set(ciks) & blocked:
        problems.append(f"confirmatory issuer {sorted(set(ciks) & blocked)}")
    if {i["ticker"] for i in periodic} & excluded():
        problems.append("ticker on the confirmatory, Track A or AI-infra list")
    n_gc = sum(i["accession"] in gc_acc for i in periodic)
    routine = [i for i in periodic if i["accession"] not in gc_acc]
    divs = sorted({sic_division(meta.get(i["ticker"], {}).get("sic")) for i in routine} - {"unknown"})
    non_dec = sorted(i["ticker"] for i in routine if non_december(meta.get(i["ticker"], {})))
    rules = manifest.get("rules", {})
    want_gc, per = rules.get("n_going_concern", N_GOING_CONCERN), rules.get("per_stratum", PER_STRATUM)
    if n_gc < want_gc:
        problems.append(f"only {n_gc} going-concern filings kept")
    # Revision 5.6: the final size and the exact familiarity quotas, recounted on what was kept
    # (a reserve from another group, or a dropped company with no substitute, is refused).
    fam = {p["ticker"]: p["familiarity"] for p in manifest["picks"] if p["case"] == "routine"}
    fam.update(manifest.get("reserve_familiarity", {}))
    unknown = sorted(i["ticker"] for i in routine if i["ticker"] not in fam)
    if unknown:
        problems.append(f"kept companies outside the selected picks and reserves {unknown}")
    counts = {g: sum(fam.get(i["ticker"]) == g for i in routine) for g in STRATA}
    if any(counts[g] != per for g in STRATA):
        problems.append(f"familiarity counts {counts}, need {per} in each of {list(STRATA)}")
    if len(periodic) != per * len(STRATA) + want_gc:
        problems.append(f"{len(periodic)} companies kept, need {per * len(STRATA) + want_gc}")
    if len(divs) < rules.get("min_divisions", MIN_DIVISIONS):
        problems.append(f"divisions {divs}")
    if len(non_dec) < rules.get("min_non_december", MIN_NON_DECEMBER):
        problems.append(f"non-December fiscal years {non_dec}")
    if problems:
        raise SystemExit("built sample refused: " + "; ".join(problems))
    return {
        "companies": len(periodic),
        "going_concern": n_gc,
        "familiarity": counts,
        "divisions": divs,
        "non_december": non_dec,
    }


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def write(out: Path, sel: dict, pool_path: Path, meta: dict, gc_rows: list[dict], query: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    lines = [
        "# X1 pilot sample, written by select_sample.py; do not edit by hand",
        *sel["primary"],
        "# reserve",
        *sel["reserve"],
    ]
    (out / "pilot_tickers.txt").write_text("\n".join(lines) + "\n")
    manifest = {
        **sel,
        "pool_sha256": hashlib.sha256(Path(pool_path).read_bytes()).hexdigest(),
        "meta": meta,
        "going_concern_query": query,
        "going_concern_hits_sha256": _sha(gc_rows),
        "rules": {
            "per_stratum": PER_STRATUM,
            "n_going_concern": N_GOING_CONCERN,
            "min_divisions": MIN_DIVISIONS,
            "min_non_december": MIN_NON_DECEMBER,
        },
    }
    (out / "sample_manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))


def main(argv=None, *, source=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", default=str(HERE / "pool.txt"))
    ap.add_argument("--out", default="runs/ai/x1_pilot")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--start", default="2025-07-01")
    ap.add_argument("--end", default="2026-06-30")
    ap.add_argument("--meta-cache", help="JSON of SEC metadata; read if present, else fetched and written")
    ap.add_argument("--gc-cache", help="JSON of going-concern search hits; read if present, else fetched")
    ap.add_argument(
        "--check-built",
        action="store_true",
        help="after build_dataset.py: check the kept companies against the quotas and the separation",
    )
    a = ap.parse_args(argv)
    out = Path(a.out)
    if a.check_built:
        meta = json.loads((Path(a.meta_cache) if a.meta_cache else out / "meta.json").read_text())
        items = json.loads((out / "items.json").read_text())
        res = check_built(out, items, meta, confirmatory_ciks(cached_ticker_map(out / "ticker_map.json")))
        print(f"built sample OK: {res}")
        return res
    pool = read_pool(Path(a.pool))
    check_pool(pool)
    gc_path = Path(a.gc_cache) if a.gc_cache else out / "gc_hits.json"
    if gc_path.exists():
        gc_rows = json.loads(gc_path.read_text())
    else:
        gc_rows = fetch_gc(a.start, a.end, source=source)
        gc_path.parent.mkdir(parents=True, exist_ok=True)
        gc_path.write_text(json.dumps(gc_rows, indent=1))
    meta_path = Path(a.meta_cache) if a.meta_cache else out / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    want = [t for t, _ in pool] + sorted({r["ticker"] for r in gc_rows} - excluded())
    missing = [t for t in want if t not in meta]
    if missing:
        meta.update(fetch_meta(missing[:200], source))  # preserve the original metadata window
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(json.dumps(meta, indent=1, sort_keys=True))
    if source:
        tmap = _x1_build_dataset().ticker_map(source.json)
        (out / "ticker_map.json").write_text(json.dumps(tmap, sort_keys=True))
    sel = select(
        pool,
        meta,
        gc_rows,
        a.seed,
        exclude_ciks=confirmatory_ciks(cached_ticker_map(out / "ticker_map.json")),
    )
    write(out, sel, Path(a.pool), meta, gc_rows, gc_query(a.start, a.end))
    print(
        f"{len(sel['primary'])} companies ({N_GOING_CONCERN} going-concern), divisions "
        f"{sel['coverage']['divisions']}, non-December fiscal years "
        f"{sel['coverage']['non_december_fiscal_year']}."
        f" {len(sel['dropped'])} exclusions logged."
        f" Next: build_dataset.py --tickers {out / 'pilot_tickers.txt'} --out {out} "
        f"--target {len(sel['primary'])} --seed {a.seed}"
    )
    return sel


if __name__ == "__main__":
    main()
