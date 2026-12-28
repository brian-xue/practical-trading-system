"""Phase 4 Experiment 3: apply the frozen confirmation tests (docs/phase4/exp3/PROTOCOL.md).

Reads results/confirm.json and protocol.json, writes results/confirm_verdicts.json and prints the
verdict tables. Run: uv run python scripts/p4e3_analyze.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from pts.strict_json import dumps_strict

OUT = Path("docs/phase4/exp3/results")


def p_upper(z: float) -> float:
    """One-sided p for H0 mean <= c against mean > c (z = (d - c) / se)."""
    return 0.5 * math.erfc(z / math.sqrt(2))


def holm(ps: list[float]) -> list[float]:
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adj = [0.0] * m
    run = 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (m - k) * ps[i]))
        adj[i] = run
    return adj


def stat(rows, env, pol, vs):
    r = rows[env][pol]
    m, se = r["d_lg_vs_em"] if vs == "em" else r["d_lg_vs_bh"]
    return m, max(se, 1e-12)


def one_sided(rows, fam, delta):
    """Tests of one direction: kind superiority (H0 d <= +delta), inferiority (H0 d >= -delta),
    non_superiority (H0 d >= +delta)."""
    cells, ps = [], []
    for env in fam["environments"]:
        for pol in fam["policies"]:
            m, se = stat(rows, env, pol, fam.get("vs", "em"))
            if fam["kind"] == "superiority":
                p = p_upper((m - delta) / se)
            elif fam["kind"] == "inferiority":
                p = p_upper((-delta - m) / se)
            else:
                p = p_upper((delta - m) / se)
            cells.append({"env": env, "policy": pol, "d": m, "se": se, "p": p})
            ps.append(p)
    for c, a in zip(cells, holm(ps), strict=True):
        c["p_holm"] = a
        c["supported"] = a < 0.05
    return cells


def classify(rows, fam, delta):
    cells, ps = [], []
    for env in fam["environments"]:
        for pol in fam["policies"]:
            m, se = stat(rows, env, pol, fam.get("vs", "em"))
            pb = p_upper((m - delta) / se)  # better: reject d <= +delta
            pw = p_upper((-delta - m) / se)  # worse: reject d >= -delta
            lo = p_upper((m + delta) / se)  # TOST: reject d <= -delta
            hi = p_upper((delta - m) / se)  # TOST: reject d >= +delta
            cells.append(
                {
                    "env": env,
                    "policy": pol,
                    "d": m,
                    "se": se,
                    "p_better": pb,
                    "p_worse": pw,
                    "tost": max(lo, hi),
                }
            )
            ps += [pb, pw]
    adj = holm(ps)
    for i, c in enumerate(cells):
        c["p_better_holm"], c["p_worse_holm"] = adj[2 * i], adj[2 * i + 1]
        if c["p_better_holm"] < 0.05:
            c["verdict"] = "better"
        elif c["p_worse_holm"] < 0.05:
            c["verdict"] = "worse"
        elif c["tost"] < 0.05:
            c["verdict"] = "equivalent"
        else:
            c["verdict"] = "inconclusive"
    return cells


def rules(res, spec):
    out = {}
    f1 = res["F1"]
    out["rule1_no_premium_without_predictability"] = all(c["supported"] for c in f1)
    out["rule1_unsupported_cells"] = [(c["env"], c["policy"]) for c in f1 if not c["supported"]]
    f2, f3, f4 = res["F2"], res["F3"], res["F4"]
    useful = {p: sum(c["supported"] for c in f2 if c["policy"] == p) >= 2 for p in {c["policy"] for c in f2}}
    danger = {p: sum(c["supported"] for c in f3 if c["policy"] == p) >= 3 for p in {c["policy"] for c in f3}}
    cand = {}
    for p in {c["policy"] for c in f4}:
        v = [c["verdict"] for c in f4 if c["policy"] == p]
        cand[p] = ("worse" not in v) and ("better" in v) and not danger.get(p, False)
    out["rule2_useful_when_reversion_known"] = useful
    out["rule3_dangerous_in_trends"] = danger
    out["rule4_candidates"] = cand
    out["rule5_no_candidate"] = not any(cand.values())
    return out


def main():
    import sys

    global OUT
    if len(sys.argv) > 2 and sys.argv[1] == "--out":
        OUT = Path(sys.argv[2])
    spec = json.loads(Path("docs/phase4/exp3/protocol.json").read_text())
    rows = json.loads((OUT / "confirm.json").read_text())["rows"]
    delta = spec["margin"]
    res = {}
    for fid, fam in spec["families"].items():
        res[fid] = classify(rows, fam, delta) if fam["kind"] == "classify" else one_sided(rows, fam, delta)
    verdict = {"families": res, "rules": rules(res, spec)}
    (OUT / "confirm_verdicts.json").write_text(dumps_strict(verdict))
    for fid, cells in res.items():
        print(f"\n{fid} ({spec['families'][fid]['kind']}, vs {spec['families'][fid].get('vs', 'em')})")
        for c in cells:
            tag = c.get("verdict", "supported" if c.get("supported") else "not supported")
            ph = c.get("p_holm", min(c.get("p_better_holm", 1), c.get("p_worse_holm", 1)))
            print(
                f"  {c['env'][:26]:26s} {c['policy']:18s} d={100 * c['d']:+6.2f}pp "
                f"se={100 * c['se']:.2f} p_holm={ph:.3g} {tag}"
            )
    print(json.dumps(verdict["rules"], indent=1, default=str))


if __name__ == "__main__":
    main()
