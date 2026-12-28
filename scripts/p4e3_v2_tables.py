"""Phase 4 Experiment 3, correction round v2: tables and figures.

Reads docs/phase4/exp3/results_v2/v2_{param,bounds,core70}.json (written by
scripts/p4e3_v2_study.py) and writes docs/phase4/exp3/V2_TABLES.md plus
figures/v2_region_maps.png. No simulation happens here.

Usage: uv run python scripts/p4e3_v2_tables.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs" / "phase4" / "exp3" / "results_v2"
OUT_MD = ROOT / "docs" / "phase4" / "exp3" / "V2_TABLES.md"
OUT_FIG = ROOT / "docs" / "phase4" / "exp3" / "figures" / "v2_region_maps.png"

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


def pp(x: float) -> str:
    return f"{100 * x:+.2f}"


def load(name: str) -> dict:
    return json.loads((RES / f"v2_{name}.json").read_text())


def cell_key(c: dict) -> tuple:
    return (c["hl"] or 10**6, c.get("x_vol", 0.0), c["sigma_x"], c["f_vol"], c["cost_bp"])


def bounds_tables(b: dict) -> list[str]:
    pols = b["meta"]["policies"]
    out: list[str] = []
    titles = {
        "main": "Main map: half-life h by stationary deviation SD sigma_X (fair value vol 12%, 5 bp)",
        "v1_xvol_rerun": "Rerun of the v1 grid in its own units: h by innovation vol x_vol",
        "f_vol": "Fair-value volatility slice (sigma_X 10%, 5 bp)",
        "cost": "Cost slice (sigma_X 10%, fair value vol 12%)",
    }
    for kind, title in titles.items():
        cells = sorted((c for c in b["cells"] if c["kind"] == kind), key=cell_key)
        if not cells:
            continue
        out += [f"### {title}", ""]
        out.append(
            "Each entry: d (pp a year of mean log growth vs the exposure-matched constant mix), "
            "simultaneous 95% interval, region code."
        )
        out.append("")
        head = "| h | sigma_X | x_vol | f_vol | cost bp | " + " | ".join(pols) + " |"
        out += [head, "|" + "---|" * (5 + len(pols))]
        for c in cells:
            xv = c.get("x_vol")
            if xv is None and c["hl"]:
                phi = 0.5 ** (1 / c["hl"])
                xv = c["sigma_x"] * (252 * (1 - phi**2)) ** 0.5
            row = [
                str(c["hl"]) if c["hl"] else "none",
                f"{100 * c['sigma_x']:.1f}%",
                f"{100 * xv:.1f}%" if xv is not None else "",
                f"{100 * c['f_vol']:.0f}%",
                f"{c['cost_bp']:.0f}",
            ]
            for p in pols:
                r = c[p]
                s = r["simultaneous"]
                row.append(f"{pp(r['d'])} [{pp(s['lo'])}, {pp(s['hi'])}] {CODE[s['region']]}")
            out.append("| " + " | ".join(row) + " |")
        out.append("")
    return out


def other_measures(b: dict) -> list[str]:
    pols = b["meta"]["policies"]
    out = ["### Main map, other comparisons: vs buy-and-hold and expected terminal wealth", ""]
    out.append(
        "Each entry: d vs buy-and-hold in mean log growth (pp a year) / log ratio of mean terminal "
        "wealth vs the exposure-matched mix (pp a year) / mean exposure. Point estimates."
    )
    out += ["", "| h | sigma_X | " + " | ".join(pols) + " |", "|---|---|" + "---|" * len(pols)]
    cells = sorted((c for c in b["cells"] if c["kind"] == "main"), key=cell_key)
    for c in cells:
        row = [str(c["hl"]) if c["hl"] else "none", f"{100 * c['sigma_x']:.1f}%"]
        for p in pols:
            r = c[p]
            row.append(f"{pp(r['d_bh'])} / {pp(r['d_lnEW'])} / {r['exp_mean_eval']:.2f}")
        out.append("| " + " | ".join(row) + " |")
    out.append("")
    return out


def region_counts(b: dict) -> list[str]:
    pols = b["meta"]["policies"]
    out = ["### Region counts on the main map (31 cells), simultaneous intervals", ""]
    out += ["| policy | " + " | ".join(CODE[k] for k in ORDER) + " |", "|---|" + "---|" * len(ORDER)]
    cells = [c for c in b["cells"] if c["kind"] == "main"]
    for p in pols:
        cnt = {k: 0 for k in ORDER}
        for c in cells:
            cnt[c[p]["simultaneous"]["region"]] += 1
        out.append(f"| {p} | " + " | ".join(str(cnt[k]) for k in ORDER) + " |")
    out += ["", "Codes: " + "; ".join(LABEL[k] for k in ORDER) + ".", ""]
    return out


def param_tables(pr: dict) -> list[str]:
    out = ["## 1. Parameterization: innovation vol, stationary SD and implied autocorrelation", ""]
    out.append(
        "sigma_X = x_vol / sqrt(252 (1 - phi^2)), phi = 0.5^(1/h). Autocorrelation of k-session "
        "log returns from the model log price = fair value (random walk, vol f_vol) + AR(1) "
        "deviation; a calculation, not a simulation. f_vol 12%."
    )
    out += ["", "### v1 grid (x_vol as used in v1) converted to sigma_X", ""]
    out.append(
        "The last two columns are what the autocorrelations would be if x_vol were read as "
        "sigma_X, the reading some v1 reports used."
    )
    out += [
        "",
        "| h | x_vol | sigma_X | ac monthly | ac yearly | ac monthly (misread) | ac yearly (misread) |",
        "|---|---|---|---|---|---|---|",
    ]
    for g in pr.get("v1_grid", []):
        out.append(
            f"| {g['hl']} | {100 * g['x_vol']:.0f}% | {100 * g['sigma_x']:.1f}% | "
            f"{g['ac_monthly']:+.3f} | {g['ac_yearly']:+.3f} | "
            f"{g['ac_monthly_if_x_vol_were_sigma_x']:+.3f} | {g['ac_yearly_if_x_vol_were_sigma_x']:+.3f} |"
        )
    out += ["", "### Main v2 grid (sigma_X held fixed, x_vol adjusted)", ""]
    out += ["| h | sigma_X | x_vol | ac daily | ac monthly | ac yearly |", "|---|---|---|---|---|---|"]
    for g in pr.get("sigma_x_grid", []):
        out.append(
            f"| {g['hl']} | {100 * g['sigma_x']:.1f}% | {100 * g['x_vol']:.1f}% | "
            f"{g['ac_daily']:+.3f} | {g['ac_monthly']:+.3f} | {g['ac_yearly']:+.3f} |"
        )
    se = pr.get("se_10y", {})
    if se:
        out += [
            "",
            "Approximate standard error of one autocorrelation estimate from ten years of "
            f"non-overlapping returns: daily {se['daily']:.3f}, monthly {se['monthly']:.3f}, "
            f"yearly {se['yearly']:.2f}.",
        ]
    out.append("")
    return out


def core_tables(c: dict) -> list[str]:
    out = ["## 3. CORE70_dip against five benchmarks (supplementary, post hoc)", ""]
    out.append(
        "d in pp a year of mean log growth, CORE70_dip minus benchmark, with its standard error "
        "(paired paths plus benchmark calibration). EW = log of the ratio of mean terminal "
        "wealth, per year. w_em: monthly exposure-matched weight; w0: initial weight of the "
        "exposure-matched passive hold. Both calibrated on independent paths."
    )
    out += [
        "",
        "| env | w_em | w0 | vs BH | vs EM monthly | vs HOLD matched | vs HOLD70+cash "
        "| EW vs BH | EW vs EM | P(under BH) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    f = lambda d, s: f"{pp(d)} ± {100 * s:.2f}"  # noqa: E731
    for r in c["by_env"]:
        out.append(
            f"| {r['env']} | {r['w_em']:.2f} | {r['w0_hold']:.2f} | "
            f"{f(r['BH']['d'], r['BH']['se'])} | {f(r['EM_monthly']['d'], r['EM_monthly']['se'])} | "
            f"{f(r['HOLD_matched']['d'], r['HOLD_matched']['se'])} | "
            f"{f(r['HOLD70_cash']['d'], r['HOLD70_cash']['se'])} | "
            f"{f(r['BH']['d_lnEW'], r['BH']['se_lnEW'])} | "
            f"{f(r['EM_monthly']['d_lnEW'], r['EM_monthly']['se_lnEW'])} | {r['BH']['p_under']:.2f} |"
        )
    out += ["", "### Decomposition of CORE70_dip minus buy-and-hold", ""]
    out.append(
        "timing = CORE70_dip minus the passive hold with the same expected average exposure; "
        "cash = that passive hold minus buy-and-hold; the two add up to the gap to buy-and-hold. "
        "Also shown: extra passive exposure above a fixed 70% core, and passive drift "
        "(passive hold minus monthly constant mix)."
    )
    out += [
        "",
        "| env | vs BH | = timing | + cash retained | extra exposure over HOLD70 | drift vs EM |",
        "|---|---|---|---|---|---|",
    ]
    for r in c["by_env"]:
        dc = r["decomp"]
        g = lambda t: f"{pp(t[0])} ± {100 * t[1]:.2f}"  # noqa: E731
        out.append(
            f"| {r['env']} | {pp(r['BH']['d'])} | {g(dc['timing_vs_hold_matched'])} | "
            f"{g(dc['cash_retained_hold_matched_minus_bh'])} | "
            f"{g(dc['extra_exposure_hold_matched_minus_hold70'])} | {g(dc['drift_hold_matched_minus_em'])} |"
        )
    e3 = next(r for r in c["by_env"] if r["env"].startswith("E3"))
    imp = e3["impair"]
    out += ["", "### E3: results by when the impairment happens", ""]
    out.append(
        f"Share of paths with an impairment before the end: {imp['p_any']:.3f}. "
        "Warm-up = the first 252 sessions, before evaluation starts."
    )
    out += [
        "",
        "| impairment | paths | share | vs BH | vs EM monthly | vs HOLD matched | vs HOLD70+cash |",
        "|---|---|---|---|---|---|---|",
    ]
    for k, v in imp["by_timing"].items():
        g = lambda t: f"{pp(t[0])} ± {100 * t[1]:.2f}"  # noqa: E731
        out.append(
            f"| {k} | {v['n']} | {v['share']:.3f} | {g(v['BH'])} | {g(v['EM_monthly'])} | "
            f"{g(v['HOLD_matched'])} | {g(v['HOLD70_cash'])} |"
        )
    out += ["", "### E3: impairment rate and severity", ""]
    out.append(
        "rate multiplies the daily transition probability 0.0003 into the impaired state; jump is "
        "the log-price jump at entry, loss its simple percentage loss. p_cum: probability of an "
        "impairment by the end of the path (analytic); p_warmup: by the end of warm-up. The "
        "impaired state also has 2% drift, 1.5x volatility and no reversion."
    )
    out += [
        "",
        "| rate | jump (log) | loss | p_cum | p_warmup | vs BH | vs EM monthly | vs HOLD70+cash | timing |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(c["e3_grid"], key=lambda r: (r["rate_mult"], -r["jump_log"])):
        g = lambda d, s: f"{pp(d)} ± {100 * s:.2f}"  # noqa: E731
        t = r["decomp"]["timing_vs_hold_matched"]
        out.append(
            f"| x{r['rate_mult']:g} | {r['jump_log']:+.2f} | {100 * r['loss_simple']:.0f}% | "
            f"{r['p_cum_path']:.2f} | {r['p_cum_warmup']:.3f} | {g(r['BH']['d'], r['BH']['se'])} | "
            f"{g(r['EM_monthly']['d'], r['EM_monthly']['se'])} | "
            f"{g(r['HOLD70_cash']['d'], r['HOLD70_cash']['se'])} | {pp(t[0])} |"
        )
    out.append("")
    return out


def figure(b: dict) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    # Diverging blue to red with a gray middle (dataviz default ramps); "?" is white.
    colors = {
        "gain_above_margin": "#1b64be",
        "gain_below_margin": "#9dc8f7",
        "within_margin_of_zero": "#efefef",
        "inconclusive": "#ffffff",
        "loss": "#ec4647",
    }
    pols = b["meta"]["policies"]
    cells = [c for c in b["cells"] if c["kind"] == "main" and c["hl"]]
    hls = sorted({c["hl"] for c in cells})
    sxs = sorted({c["sigma_x"] for c in cells})
    fig, axes = plt.subplots(1, len(pols), figsize=(3.3 * len(pols), 3.9), sharey=True)
    idx = {k: i for i, k in enumerate(ORDER)}
    cmap = ListedColormap([colors[k] for k in ORDER])
    for ax, p in zip(axes, pols, strict=True):
        grid = [[0] * len(sxs) for _ in hls]
        for c in cells:
            i, j = hls.index(c["hl"]), sxs.index(c["sigma_x"])
            reg = c[p]["simultaneous"]["region"]
            grid[i][j] = idx[reg]
            ax.text(
                j,
                i,
                f"{100 * c[p]['d']:+.2f}\n{CODE[reg]}",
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
        ax.set_title(p, fontsize=9)
        ax.set_xlabel("stationary deviation SD", fontsize=8)
        for s in ax.spines.values():
            s.set_visible(False)
    axes[0].set_ylabel("half-life (sessions)", fontsize=8)
    handles = [Patch(facecolor=colors[k], edgecolor="#999999", label=LABEL[k]) for k in ORDER]
    fig.legend(handles=handles, loc="lower center", ncol=5, fontsize=7, frameon=False)
    fig.suptitle(
        "Gain vs exposure-matched constant mix, pp a year (2,000 paths; simultaneous 95% intervals)",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.08, 1, 0.95))
    OUT_FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_FIG, dpi=140)
    plt.close(fig)


def main() -> None:
    pr, b, c = load("param"), load("bounds"), load("core70")
    lines = [
        "# Experiment 3 correction round v2: generated tables",
        "",
        "Generated by scripts/p4e3_v2_tables.py from results_v2/v2_param.json, v2_bounds.json and "
        "v2_core70.json (scripts/p4e3_v2_study.py). Synthetic markets only. Supplementary and post "
        "hoc: the frozen confirmation (PROTOCOL.md, results/) is unchanged.",
        "",
    ]
    lines += param_tables(pr)
    lines += ["## 2. Profitability boundaries per policy", ""]
    meta = b["meta"]
    lines.append(
        f"Paths {meta['paths']}, calibration paths {meta['paths_cal']}; seeds {meta['seed']} "
        f"(evaluation) and {meta['seed_cal']} (calibration), v1-grid rerun {meta['seed_rerun']} and "
        f"{meta['seed_rerun_cal']}. Margin 0.25 pp. 5 bp one-way unless stated. "
        "The standard error adds the paired-path error and "
        "the benchmark calibration error (slope of the constant mix's growth in its weight times "
        "the error of the calibrated weight). Simultaneous intervals are Bonferroni over the "
        "cells of each policy's map (31 cells on the main map), two-sided 95%. Regions: A when "
        "the whole interval is above the margin; b when it is above zero and below the margin; L "
        "when it is below zero; 0 when it lies within plus or minus the margin; ? otherwise."
    )
    lines.append("")
    lines += region_counts(b)
    lines += bounds_tables(b)
    lines += other_measures(b)
    lines += core_tables(c)
    OUT_MD.write_text("\n".join(lines) + "\n")
    figure(b)
    print(f"wrote {OUT_MD.relative_to(ROOT)} and {OUT_FIG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
