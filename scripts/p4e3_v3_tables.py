"""Phase 4 Experiment 3, final correction round v3: tables and figure.

Reads docs/phase4/exp3/results_v3/v3_{bench,power}.json (scripts/p4e3_v3_study.py),
results_v3/v3_compare.json (scripts/p4e3_v2_compare.py --base results_v2 --new results_v3) and the
v2 boundary maps, and writes docs/phase4/exp3/V3_TABLES.md plus figures/v3_core70_benchmarks.png.
No simulation happens here.

Usage: uv run --frozen python scripts/p4e3_v3_tables.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "phase4" / "exp3"
RES = DOC / "results_v3"
OUT_MD = DOC / "V3_TABLES.md"
OUT_FIG = DOC / "figures" / "v3_core70_benchmarks.png"

CODE = {
    "gain_above_margin": "A",
    "gain_below_margin": "b",
    "within_margin_of_zero": "0",
    "inconclusive": "?",
    "loss": "L",
}
ORDER = ["gain_above_margin", "gain_below_margin", "within_margin_of_zero", "inconclusive", "loss"]
LABEL = {
    "gain_above_margin": "A: gain above the 0.25 pp margin",
    "gain_below_margin": "b: gain, but below the margin",
    "within_margin_of_zero": "0: within the margin of zero",
    "inconclusive": "?: inconclusive",
    "loss": "L: loss",
}
POLICIES = ("DIP_peak_dollar", "GRID_geo_fixed", "DEV_linear", "CORE70_dip", "CORE70_grid")


def pp(x: float) -> str:
    return f"{100 * x:+.2f}"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def hlab(h) -> str:
    return "none" if h is None else str(h)


def bench_tables(b: dict) -> list[str]:
    m = b["meta"]
    out = [
        "## 1. CORE70_dip against two exposure-matched benchmarks (post hoc)",
        "",
        f"Same 31 cells and seeds as the v2 main map ({m['seed']} evaluation, {m['seed_cal']} calibration; "
        f"{m['paths']:,} and {m['paths_cal']:,} paths). Both columns estimate the same quantity, the mean "
        "annual log growth of CORE70_dip minus the benchmark on paired paths, in pp a year, with the "
        "calibration error of the matched exposure inside the standard error. Intervals are two-sided "
        "Bonferroni over the 31 cells of each map. EM = monthly constant mix at the policy's mean "
        "exposure (the v2 map, reproduced). HOLD = one purchase at the start, never rebalanced, with its "
        "initial weight set so that its mean exposure matches. HOLD - EM is the passive drift penalty: "
        "what a never-rebalanced holding loses to monthly rebalancing at the same mean exposure.",
        "",
        "| h | sigma_X | vs EM [simultaneous 95%] | reg | vs HOLD [simultaneous 95%] | reg | HOLD - EM "
        "| vs full BH |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in b["cells"]:
        em, ho, bh, dr = c["EM_monthly"], c["HOLD_matched"], c["BH"], c["hold_minus_em"]
        out.append(
            f"| {hlab(c['hl'])} | {100 * c['sigma_x']:g}% | {pp(em['d'])} [{pp(em['simultaneous']['lo'])}, "
            f"{pp(em['simultaneous']['hi'])}] | {CODE[em['simultaneous']['region']]} | {pp(ho['d'])} "
            f"[{pp(ho['simultaneous']['lo'])}, {pp(ho['simultaneous']['hi'])}] | "
            f"{CODE[ho['simultaneous']['region']]} | {pp(dr['d'])} | {pp(bh['d'])} |"
        )
    cnt = {
        k: {r: sum(c[k]["simultaneous"]["region"] == r for c in b["cells"]) for r in ORDER}
        for k in ("EM_monthly", "HOLD_matched")
    }
    out += [
        "",
        "Region counts over the 31 cells:",
        "",
        "| benchmark | A | b | 0 | ? | L |",
        "|---|---|---|---|---|---|",
    ]
    for k, lab in (("EM_monthly", "EM monthly mix"), ("HOLD_matched", "matched passive hold")):
        out.append(f"| {lab} | " + " | ".join(str(cnt[k][r]) for r in ORDER) + " |")
    disagree = [
        c
        for c in b["cells"]
        if c["EM_monthly"]["simultaneous"]["region"] != c["HOLD_matched"]["simultaneous"]["region"]
    ]
    out += [
        "",
        f"The two maps give different regions in {len(disagree)} of 31 cells. Largest HOLD - EM drift "
        f"penalty: {pp(min(c['hold_minus_em']['d'] for c in b['cells']))} pp a year.",
        "",
    ]
    return out


def power_tables(p: dict, v2: dict) -> list[str]:
    reg = {
        (c["hl"], c["sigma_x"]): {q: c[q]["simultaneous"]["region"] for q in POLICIES}
        for c in v2["cells"]
        if c["kind"] == "main"
    }
    out = [
        "## 2. Power of the ten-year monthly autocorrelation test (post hoc)",
        "",
        "Statistic: lag-1 sample autocorrelation of 120 non-overlapping 21-session log returns (demeaned). "
        "Critical values are simulated from the IID Gaussian null of the same length, so the size is "
        f"exactly 5%. Gaussian model of the v2 map (fair value vol {100 * p['meta']['f_vol']:g}%), seed "
        f"{p['meta']['seed']}, {p['meta']['reps_null']:,} null draws and {p['meta']['reps_cell']:,} draws "
        "per cell. One-sided rejects in the lower tail only.",
        "",
        "### 2.1 Null distribution and the size of textbook tests",
        "",
        "| years | null mean | null SD | 2-sided critical values | 1-sided critical value | size, asymptotic "
        "N(-1/n, 1/n) 2s / 1s | size, naive +-1.96/sqrt(n) and -1.645/sqrt(n) 2s / 1s |",
        "|---|---|---|---|---|---|---|",
    ]
    for y, v in p["null"].items():
        a, n = v["size_asymptotic_bias_corrected"], v["size_asymptotic_naive"]
        out.append(
            f"| {y} | {v['null_mean']:+.4f} | {v['null_sd']:.4f} | {v['crit_two_sided'][0]:+.3f}, "
            f"{v['crit_two_sided'][1]:+.3f} | {v['crit_one_sided_lower']:+.3f} | {a['two_sided']:.3f} / "
            f"{a['one_sided']:.3f} | {n['two_sided']:.3f} / {n['one_sided']:.3f} |"
        )
    out += [
        "",
        "### 2.2 Detection probability by cell, and each policy's v2 region",
        "",
        "Region letters are the v2 simultaneous regions against the exposure-matched monthly mix, in the "
        "order DIP, GRID, DEV, CORE70_dip, CORE70_grid. Power at or above 80% is in bold.",
        "",
        "| h | sigma_X | monthly autocorr (theory) | 10 y two-sided | 10 y one-sided | 20 y two-sided | "
        "20 y one-sided | regions |",
        "|---|---|---|---|---|---|---|---|",
    ]

    def f(x):
        return f"**{x:.2f}**" if x >= 0.8 else f"{x:.2f}"

    for c in p["cells"]:
        r = reg[(c["hl"], c["sigma_x"])]
        out.append(
            f"| {c['hl']} | {100 * c['sigma_x']:g}% | {c['rho_theory']:+.3f} | "
            f"{f(c['10']['power_two_sided'])} | {f(c['10']['power_one_sided'])} | "
            f"{f(c['20']['power_two_sided'])} | {f(c['20']['power_one_sided'])} | "
            + " ".join(CODE[r[q]] for q in POLICIES)
            + " |"
        )
    out += [
        "",
        "### 2.3 Which paying cells this test can detect",
        "",
        "| policy | cells in region A | of which 10 y power at least 80%, two-sided | one-sided "
        "| 20 y two-sided |",
        "|---|---|---|---|---|",
    ]
    for q in POLICIES:
        a = [c for c in p["cells"] if reg[(c["hl"], c["sigma_x"])][q] == "gain_above_margin"]
        out.append(
            f"| {q} | {len(a)} | {sum(c['10']['power_two_sided'] >= 0.8 for c in a)} | "
            f"{sum(c['10']['power_one_sided'] >= 0.8 for c in a)} | "
            f"{sum(c['20']['power_two_sided'] >= 0.8 for c in a)} |"
        )
    out += [
        "",
        "### 2.4 Engine cross-check",
        "",
        "The same test on monthly closes from the simulator's daily paths "
        f"({p['meta']['engine_paths']:,} paths, seed {p['meta']['engine_seed']}), using the 10-year Gaussian "
        "critical values.",
        "",
        "| h | sigma_X | engine mean autocorr | engine reject 2s | Gaussian power 2s | engine reject 1s | "
        "Gaussian power 1s |",
        "|---|---|---|---|---|---|---|",
    ]
    for e in p["engine_check"]:
        g2 = "size 0.05" if e["gauss_power_two_sided"] is None else f"{e['gauss_power_two_sided']:.3f}"
        g1 = "size 0.05" if e["gauss_power_one_sided"] is None else f"{e['gauss_power_one_sided']:.3f}"
        out.append(
            f"| {hlab(e['hl'])} | {100 * e['sigma_x']:g}% | {e['rho_mean']:+.3f} | "
            f"{e['reject_two_sided']:.3f} | {g2} | {e['reject_one_sided']:.3f} | {g1} |"
        )
    out.append("")
    return out


def compare_tables(cmp: dict) -> list[str]:
    out = [
        "## 3. Reruns on the v3 engine against v2",
        "",
        "Largest absolute difference over every numeric leaf (scripts/p4e3_v2_compare.py --base "
        "results_v2 --new results_v3).",
        "",
        "| file | numeric leaves | leaves differing by more than 1e-9 | largest difference | where |",
        "|---|---|---|---|---|",
    ]
    for k, r in cmp.items():
        out.append(f"| {k} | {r['n']:,} | {r['n_gt_1e9']:,} | {r['max']:.3g} | `{r['where']}` |")
    out.append("")
    return out


def figure(b: dict) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    colors = {
        "gain_above_margin": "#1b64be",
        "gain_below_margin": "#9dc8f7",
        "within_margin_of_zero": "#efefef",
        "inconclusive": "#ffffff",
        "loss": "#ec4647",
    }
    cells = [c for c in b["cells"] if c["hl"]]
    hls = sorted({c["hl"] for c in cells})
    sxs = sorted({c["sigma_x"] for c in cells})
    idx = {k: i for i, k in enumerate(ORDER)}
    cmap = ListedColormap([colors[k] for k in ORDER])
    panels = (("EM_monthly", "vs exposure-matched monthly mix"), ("HOLD_matched", "vs matched passive hold"))
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 4.0), sharey=True)
    for ax, (k, title) in zip(axes, panels, strict=True):
        grid = [[0] * len(sxs) for _ in hls]
        for c in cells:
            i, j = hls.index(c["hl"]), sxs.index(c["sigma_x"])
            reg = c[k]["simultaneous"]["region"]
            grid[i][j] = idx[reg]
            ax.text(
                j,
                i,
                f"{100 * c[k]['d']:+.2f}\n{CODE[reg]}",
                ha="center",
                va="center",
                fontsize=7,
                color="white" if reg in ("gain_above_margin", "loss") else "#222222",
            )
        ax.imshow(grid, cmap=cmap, vmin=-0.5, vmax=len(ORDER) - 0.5, aspect="auto")
        for i in range(len(hls)):
            for j in range(len(sxs)):
                ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, ec="white", lw=2))
        ax.set_xticks(range(len(sxs)), [f"{100 * s:g}%" for s in sxs], fontsize=8)
        ax.set_yticks(range(len(hls)), [str(h) for h in hls], fontsize=8)
        ax.set_title(title, fontsize=9)
        ax.set_xlabel("stationary deviation SD", fontsize=8)
        for s in ax.spines.values():
            s.set_visible(False)
    axes[0].set_ylabel("half-life (sessions)", fontsize=8)
    handles = [Patch(facecolor=colors[k], edgecolor="#999999", label=LABEL[k]) for k in ORDER]
    fig.legend(handles=handles, loc="lower center", ncol=3, fontsize=7, frameon=False)
    fig.suptitle(
        "CORE70_dip gain, pp a year (2,000 paths; simultaneous 95% intervals over 31 cells)", fontsize=9
    )
    fig.tight_layout(rect=(0, 0.11, 1, 0.94))
    OUT_FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_FIG, dpi=140)
    plt.close(fig)


def main() -> None:
    b = load(RES / "v3_bench.json")
    p = load(RES / "v3_power.json")
    v2 = load(DOC / "results_v2" / "v2_bounds.json")
    lines = [
        "# Experiment 3 final correction round v3: generated tables",
        "",
        "Generated by scripts/p4e3_v3_tables.py from results_v3/v3_bench.json, v3_power.json and "
        "v3_compare.json, and results_v2/v2_bounds.json. Synthetic markets only. Supplementary and post "
        "hoc: the frozen confirmation (PROTOCOL.md, results/) and the v2 results are unchanged.",
        "",
    ]
    lines += bench_tables(b)
    lines += power_tables(p, v2)
    cmp = RES / "v3_compare.json"
    if cmp.is_file():
        lines += compare_tables(load(cmp))
    OUT_MD.write_text("\n".join(lines))
    figure(b)
    print(f"wrote {OUT_MD.relative_to(ROOT)} and {OUT_FIG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
