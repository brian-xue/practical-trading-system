"""Build the X2 triage dataset on the owner's machine (EDGAR is not reachable from the cloud).

  SEC_USER_AGENT="Your Name you@example.com" uv run python experiments/ai/x2/build_dataset.py \
      --tickers experiments/ai/x1/sample_tickers.txt --prices runs/ai/x2/closes.csv \
      --out runs/ai/x2 --seed 20270104

Items are 8-K filings (primary document plus the start of exhibit 99.1) and the liquidity and
risk-factor passages of 10-Q/10-K filings, for the watch list, filed --start..--end.

Where critical events come from (so they do not depend on item codes or keywords):
- price anchor: every item filed on the session of, or the session before, a move of at least
  3 standard deviations in the stock's return minus SPY's (from --prices, the owner's own closes,
  columns session,symbol,close). The owner then labels whether the item is the cause and how severe.
- the natural stream: a seeded random sample of the remaining items, capped per company.
Hard negatives: stream items that the frozen rules flag but where no move followed; the owner
labels them like any other item. Model inputs never include the price move.

Split by time: items filed before --split are the development set (prompt wording may be tuned on
them); items after are the held-out set, labelled blind and sealed before any model run.
A 20% random subset of the held-out set is labelled a second time two weeks later to measure label
agreement (Cohen's kappa); a low kappa caps what the results can show.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common_edgar import get, get_json, html_to_text, is_track_a

HERE = Path(__file__).resolve().parent


def load_rules():
    return yaml.safe_load((HERE / "rules.yaml").read_text())


def rule_flag(text: str, items: str, rules: dict) -> bool:
    codes = {c.strip() for c in (items or "").split(",")}
    t = text.lower()
    return bool(codes & set(rules["item_codes"])) or any(p in t for p in rules["phrases"])


def trading_sessions(prices_csv: Path) -> list[str]:
    with prices_csv.open() as fh:
        return sorted({r["session"] for r in csv.DictReader(fh) if r["symbol"].upper() == "SPY"})


def big_moves(prices_csv: Path, z: float = 3.0) -> dict[str, set[str]]:
    """Sessions with |stock return - SPY return| >= z rolling-250-session SDs, per symbol."""
    by = defaultdict(dict)
    with prices_csv.open() as fh:
        for r in csv.DictReader(fh):
            by[r["symbol"].upper()][r["session"]] = float(r["close"])
    spy = by.pop("SPY")
    out = {}
    for sym, px in by.items():
        days = sorted(set(px) & set(spy))
        ex = []
        for a, b in itertools.pairwise(days):
            ex.append((b, math.log(px[b] / px[a]) - math.log(spy[b] / spy[a])))
        hits = set()
        for i in range(60, len(ex)):
            w = [e for _, e in ex[max(0, i - 250) : i]]
            m = sum(w) / len(w)
            sd = (sum((e - m) ** 2 for e in w) / (len(w) - 1)) ** 0.5
            if sd > 0 and abs(ex[i][1] - m) >= z * sd:
                hits.add(ex[i][0])
        out[sym] = hits
    return out


def liquidity_and_risk(text: str, n: int = 6000) -> str:
    keep = []
    for head in (r"liquidity and capital resources", r"risk factors"):
        m = re.search(head, text, re.I)
        if m:
            keep.append(text[m.start() : m.start() + n // 2])
    return "\n...\n".join(keep) or text[:n]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", required=True)
    ap.add_argument("--prices", required=True)
    ap.add_argument("--out", default="runs/ai/x2")
    ap.add_argument("--start", default="2025-01-01")  # as in PROTOCOL.md (was 2025-07-01)
    ap.add_argument("--end", default="2026-06-30")
    ap.add_argument("--split", default="2025-11-01")
    ap.add_argument("--stream", type=int, default=600)
    ap.add_argument("--per-company-cap", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20270104)
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    rules = load_rules()
    moves = big_moves(Path(a.prices))
    tmap = {
        v["ticker"].upper(): int(v["cik_str"])
        for v in get_json("https://www.sec.gov/files/company_tickers.json").values()
    }
    # Revision 5.1: "the session before a move" uses the trading calendar (SPY's sessions). It used
    # the list of move sessions, so an item filed the day before a move was never anchored.
    sessions = trading_sessions(Path(a.prices))
    cand = []
    tickers = [
        x.upper()
        for line in Path(a.tickers).read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
        for x in line.split()
    ]
    for t in tickers:
        if is_track_a(t) or t not in tmap:
            continue
        cik = tmap[t]
        sub = get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")["filings"]["recent"]
        for form, date, acc, doc, its in zip(
            sub["form"],
            sub["filingDate"],
            sub["accessionNumber"],
            sub["primaryDocument"],
            sub.get("items", [""] * len(sub["form"])),
            strict=False,
        ):
            if a.start <= date <= a.end and form in ("8-K", "10-Q", "10-K"):
                cand.append(
                    {
                        "ticker": t,
                        "cik": cik,
                        "form": form,
                        "filed": date,
                        "accession": acc,
                        "doc": doc,
                        "items": its or "",
                    }
                )
    nxt = {d: sessions[i + 1] for i, d in enumerate(sessions[:-1])}
    anchored = [
        c
        for c in cand
        if c["filed"] in moves.get(c["ticker"], set()) or nxt.get(c["filed"]) in moves.get(c["ticker"], set())
    ]
    rest = [c for c in cand if c not in anchored]
    rng.shuffle(rest)
    per = defaultdict(int)
    stream = []
    for c in rest:
        if per[c["ticker"]] < a.per_company_cap and len(stream) < a.stream:
            per[c["ticker"]] += 1
            stream.append(c)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for c in [*anchored, *stream]:
        base = f"https://www.sec.gov/Archives/edgar/data/{c['cik']}/{c['accession'].replace('-', '')}/"
        text = html_to_text(get(base + c["doc"]))
        text = text[:6000] if c["form"] == "8-K" else liquidity_and_risk(text)
        if is_track_a(c["ticker"], text):
            continue
        rows.append(
            {
                "item_id": f"{c['ticker']}-{c['accession']}",
                "ticker": c["ticker"],
                "day": c["filed"],
                "form": c["form"],
                "items": c["items"],
                "text": text,
                "source": "anchor" if c in anchored else "stream",
                "split": "dev" if c["filed"] < a.split else "heldout",
                "rule_flag": rule_flag(text, c["items"], rules),
            }
        )
    rng.shuffle(rows)
    with (out / "items.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    # The labelling sheet holds ids only; read each item with label.py, which shows the text and
    # never the rule flag, the source or the split (opening items.jsonl would show them). Whether
    # an anchored item caused its move is a second pass (label.py --cause, cause.csv), run only
    # after every severity is in, because it shows that a move happened.
    head = ["item_id", "severity(0-3)", "category", "note"]
    with (out / "labels.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        for r in rows:
            w.writerow([r["item_id"], "", "", ""])
    held = [r["item_id"] for r in rows if r["split"] == "heldout"]
    relabel = sorted(rng.sample(held, k=max(1, len(held) // 5))) if held else []
    (out / "relabel_subset.json").write_text(json.dumps(relabel))
    with (out / "relabel.csv").open("w", newline="") as fh:  # filled two weeks later, blind
        w = csv.writer(fh)
        w.writerow(head)
        order = list(relabel)
        random.Random(a.seed + 2).shuffle(order)  # a new order, so the second pass is not a copy
        for iid in order:
            w.writerow([iid, "", "", ""])
    print(
        f"{len(rows)} items ({len(anchored)} price-anchored, {len(held)} held out); "
        "label with label.py (labels.csv), later label.py --sheet relabel, then label.py --cause, "
        "then run make_gold.py"
    )


if __name__ == "__main__":
    main()
