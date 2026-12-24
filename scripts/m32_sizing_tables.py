"""Print compact A4 tables from docs/phase3/m32/sizing_results.json (no simulation).

uv run python scripts/m32_sizing_tables.py [--md docs/phase3/m32/sizing_tables.md]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def _f(x, k=2, pct=True):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "-inf" if x == -math.inf else "n/a"
    return f"{100 * x:.{k}f}" if pct else f"{x:.{k}f}"


def table(key: str, e: dict) -> list[str]:
    s, p = e["summary"], e["paired"]
    ref = e["reference"]
    lines = [
        f"### {key} ({e['n_paths']} paths, reference {ref})",
        "",
        "| policy | growth % (med) | d vs ref pp (se) | ES5% growth % | d ES5 pp (se) | P(DD<=-20%) "
        "| d P(DD20) pp | maxDD med % | ruin % | avg invested % | turnover x/yr | cost % | "
        "excess vs EM pp | eff. pos |",
        "|" + "---|" * 14,
    ]
    for pol in s:
        st, pr = s[pol], p.get(pol, {})
        lg = st["ann_log_growth"]
        t = st["tails"]
        lines.append(
            "| "
            + " | ".join(
                [
                    pol,
                    f"{_f(lg['mean'])} ({_f(lg['median'])})",
                    f"{_f(pr.get('d_growth'))} ({_f(pr.get('se'))})",
                    _f(t["es05_ann_log_growth"], 1),
                    f"{_f(pr.get('d_es05'), 1)} ({_f(pr.get('se_es05'), 1)})",
                    _f(t["p_drawdown_20"], 1),
                    _f(pr.get("d_p_dd20"), 1),
                    _f(st["max_drawdown"]["median"], 1),
                    _f(st["ruin"]["p_ruin"], 1),
                    _f(st["mean_gross"]["mean"], 0),
                    _f(st["turnover_ann"]["mean"], 1, pct=False),
                    _f(st["cost_drag_ann"]["mean"], 2),
                    _f(st.get("excess_vs_exposure_matched", {}).get("mean")),
                    _f(st["mean_eff_positions"]["mean"], 1, pct=False),
                ]
            )
            + " |"
        )
    return lines


def feasibility(key: str, e: dict) -> list[str]:
    out = [f"#### Paths needed for the minimum effects, {key} (80% power, two-sided 5%)", ""]
    out.append("| policy | paired SD growth pp | n for 0.25 pp | n for 1 pp ES5 | n for 2 pp P(DD20) |")
    out.append("|---|---|---|---|---|")
    for pol, pr in e["paired"].items():
        if pol == e["reference"]:
            continue
        out.append(
            f"| {pol} | {_f(pr.get('sd_paired'))} | {pr.get('n_for_0.25pp')} | "
            f"{pr.get('n_for_1pp_es05')} | {pr.get('n_for_2pp_dd20')} |"
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="docs/phase3/m32/sizing_results.json")
    ap.add_argument("--md", default="")
    a = ap.parse_args()
    r = json.loads(Path(a.json).read_text())
    lines: list[str] = []
    for key, e in r["experiments"].items():
        lines += [*table(key, e), "", *feasibility(key, e), ""]
    txt = "\n".join(lines)
    if a.md:
        Path(a.md).write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
