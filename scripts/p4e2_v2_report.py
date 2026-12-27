"""Phase 4 Experiment 2, correction round v2: before/after tables from the v1 and v2 JSON files.

    uv run python scripts/p4e2_v2_report.py            # writes docs/phase4/exp2/results/v2/tables_v2.md
    uv run python scripts/p4e2_v2_report.py --dir D    # read v2 JSON from D (smoke runs), write there

Reads only result files; it simulates nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import p4e2_confirm as K

FROZEN = Path("docs/phase4/exp2/results")
COOLDOWNS = (5, 10, 21, 42, 63)


def _j(p: Path) -> dict:
    return json.loads(p.read_text())


def pp(x: float, nd: int = 2) -> str:
    return f"{100 * x:+.{nd}f}"


def pct(x: float, nd: int = 1) -> str:
    return f"{100 * x:.{nd}f}%"


def num(x, nd: int = 0) -> str:
    if x is None:
        return "-"
    if isinstance(x, float) and x != x:
        return "-"
    return f"{x:.{nd}f}"


# ------------------------------------------------------------------ signal
def signal_section(v1: dict, v2: dict, out: list) -> None:
    f = {(r["env"], r["mu0_mult"]): r for r in v1["results"]}
    out.append(
        "## 1. Active-drawdown fallback: frozen v1 against causal v2 (log growth vs continuing, pp a year)\n"
    )
    out.append(
        "| cell | assumed skill | v1 threshold | v2 threshold | v1 frozen | v1 replay | v2 causal | v2 SE "
        "| paths whose alarms changed |"
    )
    out.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    worst, same = 0.0, True
    rows = {}
    for r in sorted(v2["results"], key=lambda r: (r["mu0_mult"], r["env"])):
        old = f[(r["env"], r["mu0_mult"])]["policies"]["active_dd_fallback"]["vs_continue"]["log_growth"][
            "mean"
        ]
        rep = r["policies"]["active_dd_fallback_v1replay"]["vs_continue"]["log_growth"]["mean"]
        new = r["policies"]["active_dd_fallback"]["vs_continue"]["log_growth"]
        worst = max(worst, abs(rep - old))
        key = (old, rep, new["mean"], r["active_dd_threshold_v2"])
        if r["env"] in rows and rows[r["env"]] != key:
            same = False
        rows.setdefault(r["env"], key)
        if r["mu0_mult"] != 1.0:
            continue
        out.append(
            f"| {r['env']} | x{r['mu0_mult']:g} | {r['thresholds_v1']['active_dd']:.3f} "
            f"| {r['active_dd_threshold_v2']:.3f} | {pp(old, 3)} | {pp(rep, 3)} | {pp(new['mean'], 3)} "
            f"| {100 * new['se']:.3f} | {r['alarm_changed_paths']} of {v2['paths']} |"
        )
    out.append(
        f"\nLargest difference between the frozen v1 numbers and their replay: {100 * worst:.6f} pp.\n"
    )
    if same:
        out.append(
            "Rows at assumed skill x0.5 and x2 are identical to the x1 rows above and are not repeated: "
            "the active-drawdown statistic does not use the assumed skill.\n"
        )


DET_ORDER = ("active_dd", "active_dd_v1", "cusum", "rollmean252", "bayes252", "bocpd", "oracle")


def detection_section(v1: dict, v2: dict, out: list) -> None:
    f = {(r["env"], r["mu0_mult"]): r for r in v1["results"]}
    out.append("## 2. Detection classes, design skill (share of breakdown paths)\n")
    out.append(
        "Timely: first raised after the break and before the signal recovered. Pre-existing: already "
        "on at the break. Late: first raised after the recovery. Never: no alarm after the break. "
        "Delay: median sessions from the break to a timely alarm. The oracle is left out: it switches "
        "at the break by construction.\n"
    )
    out.append("| cell | detector | timely | pre-existing | late | never | delay | false alarm | v1 delay |")
    out.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in v2["results"]:
        if r["mu0_mult"] != 1.0 or r["kind"] == "none":
            continue
        old = f[(r["env"], 1.0)]["policies"]
        for det in DET_ORDER[:-1]:
            d = r["detection_v2"].get(det)
            if d is None or "timely" not in d:
                continue
            v1lab = {"active_dd_v1": "active_dd_fallback", "cusum": "cusum_fallback",
                     "rollmean252": "rollmean252_fallback", "bayes252": "bayes252_gradual",
                     "bocpd": "bocpd_gradual"}.get(det)  # fmt: skip
            v1d = old.get(v1lab, {}).get("detection", {}).get("delay_median") if v1lab else None
            out.append(
                f"| {r['env']} | {det} | {pct(d['timely'])} | {pct(d['pre_existing'])} "
                f"| {pct(d.get('late_after_recovery', 0.0))} | {pct(d['never'])} "
                f"| {num(d.get('delay_median'))} "
                f"| {pct(d['false_alarm'])} | {num(v1d)} |"
            )
    out.append("\nIntact signal (kind none), false-alarm share at design skill:\n")
    out.append("| IC | " + " | ".join(DET_ORDER[:-1]) + " |")
    out.append("|---|" + "---:|" * (len(DET_ORDER) - 1))
    for r in v2["results"]:
        if r["mu0_mult"] == 1.0 and r["kind"] == "none":
            out.append(
                f"| {r['ic']:g} | "
                + " | ".join(pct(r["detection_v2"][d]["false_alarm"]) for d in DET_ORDER[:-1])
                + " |"
            )
    out.append("\n## 3. Recovery after a temporary failure, design skill\n")
    out.append(
        "Only paths in alarm when the signal returned count. Resumed: share of those that leave alarm "
        "before the end of the path; delay: median (90th percentile) sessions from the return to "
        "leaving alarm, among those that do.\n"
    )
    out.append("| cell | detector | in alarm at the return | resumed | never resumed | delay | v1 reported |")
    out.append("|---|---|---:|---:|---:|---:|---:|")
    for r in v2["results"]:
        if r["mu0_mult"] != 1.0 or not r["kind"].startswith("temporary"):
            continue
        old = f[(r["env"], 1.0)]["policies"]
        for det in DET_ORDER[:-1]:
            d = r["detection_v2"].get(det)
            if d is None or "alarmed_at_recovery" not in d:
                continue
            v1lab = {"active_dd_v1": "active_dd_fallback", "cusum": "cusum_fallback",
                     "rollmean252": "rollmean252_fallback"}.get(det)  # fmt: skip
            v1d = old.get(v1lab, {}).get("detection", {}).get("recovery_delay_median") if v1lab else None
            dl = (
                f"{num(d.get('recovery_delay_median'))} ({num(d.get('recovery_delay_p90'))})"
                if d.get("resumed_share")
                else "-"
            )
            out.append(
                f"| {r['env']} | {det} | {pct(d['alarmed_at_recovery'])} "
                f"| {pct(d.get('resumed_share', 0.0))} "
                f"| {pct(d.get('never_resumed', 0.0))} | {dl} | {num(v1d)} |"
            )
    out.append("")


def misspec_section(v1: dict, v2: dict, out: list) -> None:
    f = {(r["kind"], r["ic"], r["mu0_mult"]): r for r in v1["results"]}
    out.append("## 4. Post-hoc misspecification check (active-drawdown fallback vs continuing, pp a year)\n")
    out.append("| kind | IC | assumed skill | v1 | v2 causal | v2 SE | v2 timely | v2 false alarm |")
    out.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in v2["results"]:
        o = f[(r["kind"], r["ic"], r["mu0_mult"])]["policies"]["active_dd_fallback"]["vs_continue"][
            "log_growth"
        ]
        n = r["vs_continue"]["log_growth"]
        d = r["detection_v2"]
        out.append(
            f"| {r['kind']} | {r['ic']:g} | x{r['mu0_mult']:g} | {pp(o['mean'], 3)} | {pp(n['mean'], 3)} "
            f"| {100 * n['se']:.3f} | {pct(d['timely']) if 'timely' in d else '-'} "
            f"| {pct(d['false_alarm'])} |"
        )
    out.append("")


# ------------------------------------------------------------------ cap
def cap_section(cap: dict, tests_v1: dict, out: list) -> None:
    out.append(
        f"## 5. Drawdown limit: breaches of the executed account ({cap['paths']:,} paths per environment)\n"
    )
    for lab in cap["rules"]:
        lim = 1 - cap["rules"][lab][0]
        out.append(f"### {lab} (limit {lim:.0%})\n")
        cols = (
            "v1_paper_k5",
            "v1_paper_k0",
            "v1_paper_k5_no_band",
            "v2_exec_k5",
            "v2_exec_k20",
            "v2_exec_small",
        )
        out.append("| environment | " + " | ".join(cols) + " |")
        out.append("|---|" + "---:|" * len(cols))
        tot = {c: [0, 0, 0.0, 0.0] for c in cols}
        for r in cap["results"]:
            b = r["breach"][lab]
            cells = []
            for c in cols:
                s = b[c]
                tot[c][0] += s["breaches"]
                tot[c][1] += s["paths"]
                tot[c][2] = max(tot[c][2], s["max_dd_worst"])
                tot[c][3] = max(tot[c][3], s["excess_max"])
                cells.append(f"{s['breaches']} (worst {pct(s['max_dd_worst'])})")
            out.append(f"| {r['env']} | " + " | ".join(cells) + " |")
        out.append(
            "| **all** | "
            + " | ".join(
                f"**{t[0]} of {t[1]}** ({pct(t[0] / t[1], 2)}; worst {pct(t[2])})" for t in tot.values()
            )
            + " |"
        )
        out.append(
            "\nLargest excess over the limit: "
            + ", ".join(f"{c} {100 * t[3]:.2f} pp" for c, t in tot.items())
            + ".\n"
        )
    fam = {
        "P1": "P1 primary: candidate vs exposure-matched constant, 5 bp",
        "S1": "S1: candidate vs buy-and-hold, 5 bp",
        "S2": "S2: candidate vs volatility-matched constant, 5 bp",
        "S3": "S3: candidate vs exposure-matched constant, 20 bp",
        "S4": "S4: candidate vs exposure-matched constant, small account",
    }
    out.append(
        "### Executed cap 20%_m3: economics (log growth difference, pp a year; v1 paper cap in brackets)\n"
    )
    out.append(
        "| environment | exposure k5 | vs B&H k5 | vs matched exposure k5 | vs matched vol k5 | k20 | small "
        "| vs v1 paper cap k5 |"
    )
    out.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in cap["results"]:
        c = r["cells"]

        def v1m(code, env=r["env"]):
            it = tests_v1["families"][fam[code]].get(f"ddcap20%_m3 | {env}")
            return pp(it["mean"]) if it else "-"

        out.append(
            f"| {r['env']} | {c['k5']['summary']['gross']:.2f} "
            f"| {pp(c['k5']['vs_bh']['log_growth']['mean'])} ({v1m('S1')}) "
            f"| {pp(c['k5']['vs_matched_exposure']['log_growth']['mean'])} ({v1m('P1')}) "
            f"| {pp(c['k5']['vs_matched_vol']['log_growth']['mean'])} ({v1m('S2')}) "
            f"| {pp(c['k20']['vs_matched_exposure']['log_growth']['mean'])} ({v1m('S3')}) "
            f"| {pp(c['small']['vs_matched_exposure']['log_growth']['mean'])} ({v1m('S4')}) "
            f"| {pp(c['k5']['vs_v1_paper_cap']['log_growth']['mean'], 3)} |"
        )
    out.append("")


# ------------------------------------------------------------------ duration grid
def vshape_section(vs: dict, out: list) -> dict:
    cells = vs["results"]
    labs = list(cells[0]["policies"])
    verdict = {}
    for ctr in ("vs_bh", "vs_matched_exposure"):
        cls = {}
        for lab in labs:
            ps = {(c["fall"], c["recover"]): c["policies"][lab][ctr]["log_growth"]["p"] for c in cells}
            adj = K.holm(ps)
            for c in cells:
                key = (c["fall"], c["recover"])
                d = c["policies"][lab][ctr]["log_growth"]
                dd = c["policies"][lab][ctr]["max_dd"]["mean"]
                cls[(lab, key)] = K.classify(d, adj[key], dd)
        verdict[ctr] = cls
    out.append(
        f"## 6. Fall and recovery durations (V-shaped episodes, {vs['paths']:,} paths per cell, 5 bp)\n"
    )
    out.append(
        "Log growth difference, pp a year. Rows: fall length; columns: recovery length (sessions). "
        "Classes after Holm over the 16 cells of each policy: B better, b better below margin, "
        "= equivalent, w worse below margin, W worse, ? inconclusive.\n"
    )
    code = {"better": "B", "better, below margin": "b", "equivalent": "=", "worse, below margin": "w",
            "worse": "W", "inconclusive": "?"}  # fmt: skip
    falls, recs = vs["falls"], vs["recovers"]
    grid = {(c["fall"], c["recover"]): c for c in cells}
    summary_rows = []
    for lab in labs:
        for ctr, name in (("vs_bh", "buy-and-hold"), ("vs_matched_exposure", "matched exposure")):
            out.append(f"### {lab} vs {name}\n")
            out.append("| fall \\ recovery | " + " | ".join(str(r) for r in recs) + " |")
            out.append("|---|" + "---:|" * len(recs))
            for f in falls:
                row = []
                for r in recs:
                    d = grid[(f, r)]["policies"][lab][ctr]["log_growth"]["mean"]
                    c = verdict[ctr][(lab, (f, r))].split(";")[0]
                    row.append(f"{pp(d)} {code[c]}")
                out.append(f"| {f} | " + " | ".join(row) + " |")
            out.append("")
        not_worse = sum(
            1 for k in grid if not verdict["vs_matched_exposure"][(lab, k)].split(";")[0].startswith("worse")
        )
        beats_bh = sum(1 for k in grid if verdict["vs_bh"][(lab, k)].split(";")[0].startswith("better"))
        worse_bh = sum(1 for k in grid if verdict["vs_bh"][(lab, k)].split(";")[0].startswith("worse"))
        summary_rows.append((lab, not_worse, beats_bh, worse_bh))
    out.append("### Summary across the 16 cells\n")
    out.append(
        "| policy | not worse than matched exposure | better than B&H | worse than B&H "
        "| robust (>= 12 of 16) |"
    )
    out.append("|---|---:|---:|---:|---|")
    for lab, nw, b, w in summary_rows:
        out.append(f"| {lab} | {nw} | {b} | {w} | {'yes' if nw >= 12 else 'no'} |")
    out.append("")
    return {lab: nw for lab, nw, _, _ in summary_rows}


def tests_section(t: dict, out: list) -> None:
    out.append("## 7. Rebuilt test families: class changes from v1 to v2\n")
    if not t["changes"]:
        out.append("No class changed.\n")
        return
    out.append("| family | item | v1 | v2 | source |")
    out.append("|---|---|---|---|---|")
    for ch in t["changes"]:
        out.append(
            f"| {ch['family'].split(':')[0]} | {ch['item']} | {ch['v1']} | {ch['v2']} | {ch['source']} |"
        )
    out.append("")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="docs/phase4/exp2/results/v2")
    a = ap.parse_args()
    d = Path(a.dir)
    out = [
        "# Experiment 2 correction round v2: before and after tables",
        "",
        "Generated by `scripts/p4e2_v2_report.py` from `results/*.json` (frozen v1) and `results/v2/*.json`.",
        "Protocol: `PROTOCOL_V2_AMENDMENT.md`.",
        "",
    ]
    sig1 = _j(FROZEN / "confirm_signal.json")
    sig2 = _j(d / "signal_v2.json")
    signal_section(sig1, sig2, out)
    detection_section(sig1, sig2, out)
    misspec_section(_j(FROZEN / "posthoc_misspec.json"), _j(d / "posthoc_misspec_v2.json"), out)
    cap_section(_j(d / "cap_v2.json"), _j(FROZEN / "confirm_tests.json"), out)
    vshape_section(_j(d / "vshape_v2.json"), out)
    tests_section(_j(d / "tests_v2.json"), out)
    (d / "tables_v2.md").write_text("\n".join(out) + "\n")
    print("WROTE", d / "tables_v2.md")


if __name__ == "__main__":
    main()
