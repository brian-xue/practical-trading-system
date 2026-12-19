"""Markdown tables from reports/b1/validation/summary.json (run after `b1_validate.py summarize`)."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def pct(r: dict | None) -> str:
    if not r or r.get("rate") is None:
        return "n/a"
    lo, hi = r["ci95"]
    return f"{100 * r['rate']:.1f}% ({100 * lo:.1f}-{100 * hi:.1f})"


def cnt(r: dict) -> str:
    return f"{r['count']}/{r['n']}"


def main() -> None:
    s = json.loads((HERE / "summary.json").read_text())
    sc = s["scenarios"]
    out = [f"Config SHA-256 at summary: `{s['config_sha256']}`", ""]

    out += [
        "## Null and partial-null scenarios (rate, Clopper-Pearson 95% interval)",
        "",
        "| Scenario | n | B-1a supported | B-1b supported | Family (locked rev 3.1) | rev 2 rule family | "
        "rev 3 pooled-cluster family | analytic only family |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for n, v in sc.items():
        if n[:2] not in ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"):
            continue
        fr = v["family_rules"]
        out.append(
            f"| {n} | {v['n']} | {pct(v['B-1a']['statistical_support'])} | "
            f"{pct(v['B-1b']['statistical_support'])} | {pct(v['family_any_support'])} | "
            f"{pct(fr['rev2_analytic_bootstrap'])} | {pct(fr['rev3_pooled_cluster'])} | "
            f"{pct(fr['analytic_only'])} |"
        )
    out += [
        "",
        "S1 and S2 carry a real effect in one hypothesis; their family rate is not an error rate.",
        "",
    ]

    out += [
        "## Per-hypothesis rules under the baseline null (S0)",
        "",
        "| Rule | B-1a | B-1b |",
        "|---|---|---|",
    ]
    if "S0_baseline_null" in sc:
        v = sc["S0_baseline_null"]
        for rule in v["B-1a"]["rules"]:
            out.append(f"| {rule} | {pct(v['B-1a']['rules'][rule])} | {pct(v['B-1b']['rules'][rule])} |")
    out.append("")

    out += [
        "## Equivalence (stop_equivalent) at and beyond the margins",
        "",
        "| Scenario | Hypothesis | True effect | Robust TOST, stop_equivalent | NW/DK-only TOST and t < 1 |",
        "|---|---|---|---|---|",
    ]
    eq_rows = [
        ("S0_baseline_null", "B-1a", "0 (inside)"),
        ("S0_baseline_null", "B-1b", "0 (inside)"),
        ("S1_partial_b1a_effect", "B-1a", "IC +0.02 (upper margin)"),
        ("P4_b1a_ic_0.030", "B-1a", "IC +0.03 (beyond)"),
        ("T1_lower_boundary", "B-1a", "IC -0.02 (lower margin)"),
        ("T2_beyond_lower_boundary", "B-1a", "IC -0.025 (beyond)"),
        ("T3_lower_boundary_strong_issuer", "B-1a", "IC -0.02, strong issuer effects"),
        ("S2_partial_b1b_effect", "B-1b", "beta +0.10 (upper margin)"),
        ("P6_b1b_beta_0.15", "B-1b", "beta +0.15 (beyond)"),
        ("T1_lower_boundary", "B-1b", "beta -0.10 (lower margin)"),
        ("T2_beyond_lower_boundary", "B-1b", "beta -0.125 (beyond)"),
        ("T3_lower_boundary_strong_issuer", "B-1b", "beta -0.10, strong issuer effects"),
    ]
    for n, h, lab in eq_rows:
        if n in sc:
            v = sc[n][h]
            out.append(
                f"| {n} | {h} | {lab} | {pct(v['stop_equivalent'])} | "
                f"{pct(v['tost_naive_equivalent_and_t_below_1'])} |"
            )
    out.append("")

    out += [
        "## Power of the complete locked rule (Holm, all three tests, gates)",
        "",
        "| Scenario | Target | Achieved mean estimate | Statistical support | Economic threshold | "
        "Eligible prospective | Inconclusive | Any stop (wrong here) | stop_equivalent |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    pw = [
        ("P1_b1a_ic_0.005", "B-1a"),
        ("P2_b1a_ic_0.010", "B-1a"),
        ("P3_b1a_ic_0.015", "B-1a"),
        ("S1_partial_b1a_effect", "B-1a"),
        ("P4_b1a_ic_0.030", "B-1a"),
        ("P5_b1b_beta_0.05", "B-1b"),
        ("S2_partial_b1b_effect", "B-1b"),
        ("P6_b1b_beta_0.15", "B-1b"),
    ]
    for n, h in pw:
        if n not in sc:
            continue
        v, a = sc[n], sc[n]["achieved"]
        tgt = f"IC {v['target_ic']}" if h == "B-1a" else f"beta {v['target_beta']}"
        ach = (
            f"IC {a['b1a_mean_ic']:.4f}, net {100 * a['b1a_mean_net_monthly']:.3f}%/mo"
            if h == "B-1a"
            else f"beta {a['b1b_mean_beta']:.3f}"
        )
        r = v[h]
        out.append(
            f"| {n} | {tgt} | {ach} | {pct(r['statistical_support'])} | {pct(r['economic_threshold'])} | "
            f"{pct(r['eligible_prospective'])} | {pct(r['inconclusive'])} | {pct(r['stop_any'])} | "
            f"{pct(r['stop_equivalent'])} |"
        )
    out.append("")

    d = s.get("draw_count_check")
    if d:
        out += [
            "## Bootstrap draw count (S0 seeds, 1,999 against 10,000 draws)",
            "",
            f"- pairs: {d['pairs']}; both outcomes agree: {pct(d['both_outcomes_agree'])}",
            f"- family rate at 1,999: {pct(d['family_1999'])}; at 10,000: {pct(d['family_10000'])}",
            f"- largest bootstrap p difference: {d['max_abs_bootstrap_p_diff']}",
            "",
        ]

    out += ["## Pre-registered acceptance criteria", "", "```", json.dumps(s["acceptance"], indent=1), "```"]
    miss = ", ".join(f"{n} {v['missing_p_reps']}" for n, v in sc.items() if v["missing_p_reps"])
    out += ["", f"Replications with a missing p: {miss or 'none'}"]
    (HERE / "VALIDATION_TABLES.md").write_text(
        "# B-1 validation tables (generated)\n\n" + "\n".join(out) + "\n"
    )


if __name__ == "__main__":
    main()
