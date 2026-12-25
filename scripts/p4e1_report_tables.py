"""Print the Markdown tables used in docs/phase4/exp1/CONFIRMATION_RESULTS.md and ECONOMIC_ATTRIBUTION.md.

Reads results/confirmation.json and results/attribution.json; no simulation.

    uv run --frozen python scripts/p4e1_report_tables.py > /tmp/p4e1_tables.md
"""

from __future__ import annotations

import json
from pathlib import Path

RES = Path(__file__).resolve().parents[1] / "docs/phase4/exp1/results"
SHORT = {
    "A5 immediate weekly": "Weekly, full (baseline)",
    "A1 immediate daily": "Daily, full",
    "A21 immediate monthly": "Monthly, full",
    "B partial 0.2": "Partial 0.2",
    "B partial, cost-scaled": "Partial, cost-scaled",
    "D band 0.05 to boundary, zero exit": "Band 5 pp to boundary",
    "A5 weekly, exposure-matched to the band": "Weekly at 0.58 gross (band benchmark)",
    "F forecast EWMA 10": "Forecast EWMA 10 [F]",
    "F forecast EWMA 5 + B partial 0.5": "Forecast EWMA 5 + partial 0.5 [F]",
    "F forecast Kalman + B partial 0.5": "Forecast Kalman + partial 0.5 [F]",
}


def pct(x, d=2):
    return "n/a" if x is None else f"{100 * x:.{d}f}"


def cell_table(c):
    out = [
        "| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | "
        "P(DD>20%) | Cost drag % | Capture % | Class |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for p, s in c["summary"].items():
        v = c["vs_baseline"].get(p)
        if v:
            lg = v["log_growth"]
            diff = f"{100 * lg['mean']:+.2f} [{100 * lg['ci95'][0]:+.2f}, {100 * lg['ci95'][1]:+.2f}]"
            cls = v["class"]
        else:
            diff, cls = "—", "baseline"
        out.append(
            f"| {SHORT.get(p, p)} | {pct(s['log_growth'])} ({pct(s['log_growth_se'])}) | {diff} | "
            f"{s['turnover']:.1f} | {s['gross_intraday']:.2f} | {pct(s['max_dd'], 1)} | "
            f"{s['p_dd_gt_20']:.2f} | {pct(s['cost_drag'])} | {pct(s['pred_capture'])} | {cls} |"
        )
    return "\n".join(out)


def window_table(c):
    keys = [k for k in next(iter(c["summary"].values())) if k.startswith("win_") and not k.endswith("_se")]
    head = "| Policy | " + " | ".join(f"{k[4:]} log growth % (SE)" for k in keys) + " |"
    out = [head, "|---|" + "---:|" * len(keys)]
    for p, s in c["summary"].items():
        out.append(
            f"| {SHORT.get(p, p)} | " + " | ".join(f"{pct(s[k])} ({pct(s[k + '_se'])})" for k in keys) + " |"
        )
    return "\n".join(out)


def primary_table(conf):
    out = [
        "| Test | Diff pp | SE | 95% CI | Holm p | Side |",
        "|---|---:|---:|---|---:|---|",
    ]
    for k, v in conf["primary_tests"].items():
        cell, rest = k.split(":", 1)
        name = rest
        for long, short in SHORT.items():
            name = name.replace(long, short)
        name = name.replace(" vs A5", " vs weekly").replace("exposure-matched A5", "weekly at 0.58 gross")
        out.append(
            f"| {cell} {name} | {100 * v['mean']:+.2f} | {100 * v['se']:.2f} | "
            f"[{100 * v['ci95'][0]:+.2f}, {100 * v['ci95'][1]:+.2f}] | {v['p_holm']:.2g} | {v['side']} |"
        )
    return "\n".join(out)


def ranking_table(conf):
    out = []
    for rid, r in conf["ranking"].items():
        out.append(f"\n**{rid}: base market, {r['cost_bp']} bp, 2,000 paths**\n")
        mgrs = ["A5 immediate weekly", "A21 immediate monthly", "F forecast EWMA 5 + B partial 0.5"]
        out.append("| Target | " + " | ".join(SHORT[m] for m in mgrs) + " |")
        out.append("|---|---:|---:|---:|")
        for t in ("equal_eligible", "capped_linear", "top3", "fixed_fractional"):
            out.append(
                f"| {t} | "
                + " | ".join(
                    f"{pct(r['summary'][f'{t}|{m}']['log_growth'])} "
                    f"(turnover {r['summary'][f'{t}|{m}']['turnover']:.0f}, "
                    f"gross {r['summary'][f'{t}|{m}']['gross_intraday']:.2f})"
                    for m in mgrs
                )
                + " |"
            )
        cl = r["capped_linear_vs_equal"]
        out.append(
            "\nCapped linear minus equal-eligible: "
            + "; ".join(
                f"{SHORT[m]} {100 * cl[m]['mean']:+.2f} pp (SE {100 * cl[m]['se']:.2f})" for m in mgrs
            )
        )
    return "\n".join(out)


def attribution_table(att, cid):
    rows = att["confirmation"][cid]["rows"]
    out = [
        "| Policy | Net arith. diff pp | = gross diff pp | + costs saved pp | Log-growth diff pp | "
        "Capture kept vs daily | Turnover ratio | Layer |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for p, r in rows.items():
        kept = (
            "n/a (near-zero)"
            if r["capture_retained_vs_daily"] is None
            else f"{r['capture_retained_vs_daily']:.2f}"
        )
        out.append(
            f"| {SHORT.get(p, p)} | {100 * r['arith_diff']:+.2f} | {100 * r['gross_return_diff']:+.2f} | "
            f"{100 * r['cost_saved']:+.2f} | {100 * r['log_growth_diff']:+.2f} | {kept} | "
            f"{r['turnover_ratio']:.2f} | {r['layer']} |"
        )
    return "\n".join(out)


def main():
    conf = json.loads((RES / "confirmation.json").read_text())
    att = json.loads((RES / "attribution.json").read_text())
    print("## Primary family\n")
    print(primary_table(conf))
    for cid, c in conf["cells"].items():
        print(f"\n## {cid}: {c['env']}, {c['cost_bp']} bp ({c['role']})\n")
        print(cell_table(c))
        if c.get("windows"):
            print()
            print(window_table(c))
    print("\n## Ranking family\n")
    print(ranking_table(conf))
    for cid in ("C1", "C2", "C6", "C8"):
        print(f"\n## Attribution {cid}\n")
        print(attribution_table(att, cid))


if __name__ == "__main__":
    main()
