"""X6 assignment: 8 companies, two consecutive quarterly filings each (16 documents), every
document read once. Within each company one filing is read with the AI summary and one without;
which comes first is balanced, 2 AI-first and 2 AI-second inside each familiarity stratum. With
y = log reading time, company effect mu_c, AI effect tau and second-filing (learning) effect lam:
  AI-first company:  y1 - y2 = tau - lam      AI-second company: y2 - y1 = tau + lam
so the mean of the signed differences estimates tau with lam cancelled, and half their gap
estimates lam. Sessions run in ABBA blocks so fatigue and practice over the weeks do not line up
with one condition. Companies are drawn from the owner's lists by seed; nothing here reads data."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

FAMILIAR = ["CSCO", "NTGR", "CIEN", "EXTR", "TXN", "ADI", "MCHP", "KEYS", "NTAP", "FFIV"]
UNFAMILIAR = ["TRV", "ALL", "CINF", "FITB", "HBAN", "O", "PSA", "VRTX", "INCY", "KMB", "EOG", "COP"]


def assign(seed: int = 20270104, per_stratum: int = 4) -> dict:
    if per_stratum % 2:
        raise ValueError("per_stratum must be even so AI-first and AI-second balance")
    rng = random.Random(seed)
    companies = []
    for stratum, pool in (("familiar", FAMILIAR), ("unfamiliar", UNFAMILIAR)):
        pick = rng.sample(pool, per_stratum)
        orders = ["ai_first"] * (per_stratum // 2) + ["ai_second"] * (per_stratum // 2)
        rng.shuffle(orders)
        companies += [
            {"ticker": t, "stratum": stratum, "order": o} for t, o in zip(pick, orders, strict=True)
        ]
    rng.shuffle(companies)
    # Two passes: every company's first filing in pass 1, its second in pass 2 (a quarter later
    # in filing time, so the learning effect is the one a real reader has). Within each pass the
    # documents are grouped into sessions of 4 and ordered ABBA by condition where possible.
    docs = []
    for pass_no in (1, 2):
        block = []
        for c in companies:
            ai = (c["order"] == "ai_first") == (pass_no == 1)
            block.append(
                {
                    "ticker": c["ticker"],
                    "stratum": c["stratum"],
                    "filing": pass_no,
                    "condition": "ai" if ai else "plain",
                }
            )
        ai_docs = [d for d in block if d["condition"] == "ai"]
        plain = [d for d in block if d["condition"] == "plain"]
        pattern = ("ai", "plain", "plain", "ai") if pass_no == 1 else ("plain", "ai", "ai", "plain")
        ordered = []
        while ai_docs or plain:
            for p in pattern:
                src = ai_docs if p == "ai" else plain
                if not src:
                    src = plain or ai_docs
                ordered.append(src.pop(0))
        docs += ordered
    for i, d in enumerate(docs):
        d["seq"], d["session"] = i + 1, i // 4 + 1
    return {"seed": seed, "companies": companies, "documents": docs}


def estimate(times: dict[tuple[str, int], float], companies: list[dict]) -> dict:
    """tau (AI effect on log time) and lam (learning effect), both in log points."""
    import math

    signed, gaps = [], []
    for c in companies:
        y1, y2 = math.log(times[(c["ticker"], 1)]), math.log(times[(c["ticker"], 2)])
        d = (y1 - y2) if c["order"] == "ai_first" else (y2 - y1)
        signed.append(d)
        gaps.append(-1 if c["order"] == "ai_first" else 1)
    n = len(signed)
    tau = sum(signed) / n
    lam = sum(g * d for g, d in zip(gaps, signed, strict=True)) / n
    sd = (sum((d - tau) ** 2 for d in signed) / max(n - 1, 1)) ** 0.5
    return {"tau": tau, "lam": lam, "se_tau": sd / n**0.5, "time_ratio_ai": math.exp(tau), "n_companies": n}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20270104)
    ap.add_argument("--per-stratum", type=int, default=4)
    ap.add_argument("--out", default="runs/ai/x6/assignment.json")
    a = ap.parse_args(argv)
    p = Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(assign(a.seed, a.per_stratum), indent=1))
    print(p)


if __name__ == "__main__":
    main()
