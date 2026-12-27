"""Phase 4 Experiment 2: tables and figures from the frozen confirmation (exp2-confirmation-v1).

Reads ``docs/phase4/exp2/results/confirm_*.json`` (and, for the persistence figure only, the
exploration sweep), writes ``results/confirm_tables.md`` and ``figures/*.png``. Trajectory
figures re-simulate a few paths on a separate illustration seed (31227009); they illustrate
mechanisms and are not evidence.

    uv run --frozen python scripts/p4e2_report.py tables
    uv run --frozen python scripts/p4e2_report.py figures
"""

# ruff: noqa: RUF001, E501
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p4e2_common as C
import p4e2_confirm as K

from pts.portfolio.position import breakdown as B
from pts.portfolio.position import dynamic as D
from pts.portfolio.position import env2 as E

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/phase4/exp2/results"
FIG = ROOT / "docs/phase4/exp2/figures"
SEED_ILLUSTRATION = 31227009

# validated default palette (dataviz skill), light mode, fixed slot order
S = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID, SURF, BASE = "#191919", "#666666", "#e7e7e7", "#ffffff", "#c2c2c2"
plt.rcParams.update(
    {
        "figure.facecolor": SURF,
        "axes.facecolor": SURF,
        "axes.edgecolor": BASE,
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "text.color": INK,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 9.5,
        "lines.linewidth": 2,
        "legend.frameon": False,
    }
)
DIVERGING = LinearSegmentedColormap.from_list("div", ["#ec4647", "#efefef", "#1b64be"])

ENV_SHORT = {
    "iid_zero_premium": "IID, no premium",
    "iid_drift": "IID, drift",
    "iid_fat_tails": "IID, fat tails",
    "trend_weak": "weak trend",
    "trend_strong": "strong trend",
    "mean_reversion": "mean reversion",
    "regime_bear": "deep bear regime",
    "regime_mild": "mild bear regime",
    "vol_clustering": "vol clustering",
    "crash_gaps": "crash gaps",
    "v_recovery": "V recoveries",
    "impairment": "impairment",
}
CODE = {
    "better": "B",
    "worse": "W",
    "equivalent": "=",
    "better, below margin": "b",
    "worse, below margin": "w",
    "inconclusive": "?",
}


def load(name):
    return json.loads((RES / name).read_text())


def pp(x):
    return f"{100 * x:+.2f}"


def cls_code(c):
    base = c.split(";")[0]
    return CODE[base] + ("↓" if "lower drawdown" in c else "↑" if "higher drawdown" in c else "")


# ------------------------------------------------------------------ tables
def tables():
    ab = load("confirm_ab.json")
    tests = load("confirm_tests.json")
    sig = load("confirm_signal.json")
    dec = load("confirm_decomp.json")
    rows = {r["env"]: r["cells"] for r in ab["results"]}
    envs = [e for e in K.AB_ENVS]
    cands = list(K.AB_CANDIDATES)
    L = []
    w = L.append
    w("# Experiment 2 — confirmation tables\n")
    w(
        f"Protocol `{tests['protocol']}`. 2A/2B: {ab['paths']} paired paths per environment, seed {ab['seed']}; "
        f"2C: {sig['paths']} paths, seed {sig['seed']}, thresholds calibrated on seed {sig['cal_seed']} "
        f"({sig['cal_paths']} intact paths). Differences are yearly log growth in percentage points (pp). "
        "Class codes: B better, W worse (Holm p < 0.05 and at least 0.25 pp), = equivalent (90% CI inside "
        "±0.25 pp), b / w better / worse below the margin, ? inconclusive; ↓ / ↑ mean maximum drawdown "
        "at least 2 pp lower / higher.\n"
    )

    # class counts per family
    w("## 1. Class counts per family\n")
    w("| Family | Tests | B | b | = | w | W | ? |")
    w("|---|---:|---:|---:|---:|---:|---:|---:|")
    for f, v in tests["families"].items():
        cnt = {k: 0 for k in CODE.values()}
        for t in v.values():
            cnt[CODE[t["class"].split(";")[0]]] += 1
        w(f"| {f} | {len(v)} | {cnt['B']} | {cnt['b']} | {cnt['=']} | {cnt['w']} | {cnt['W']} | {cnt['?']} |")
    w("")

    def matrix(fam_key, title, envs_, labs, keyfmt="{lab} | {env}"):
        fam = tests["families"][fam_key]
        w(f"## {title}\n")
        w("| Policy | " + " | ".join(ENV_SHORT.get(e, e) for e in envs_) + " |")
        w("|---|" + "---:|" * len(envs_))
        for lab in labs:
            cells = []
            for e in envs_:
                t = fam[keyfmt.format(lab=lab, env=e)]
                cells.append(f"{pp(t['mean'])} {cls_code(t['class'])}")
            w(f"| {lab} | " + " | ".join(cells) + " |")
        w("")

    fams = list(tests["families"])
    matrix(fams[0], "2. P1 primary: candidate minus exposure-matched constant, 5 bp", envs, cands)
    matrix(fams[1], "3. S1: candidate minus buy-and-hold, 5 bp", envs, cands)
    matrix(fams[2], "4. S2: candidate minus volatility-matched constant, 5 bp", envs, cands)
    matrix(fams[3], "5. S3: candidate minus exposure-matched constant, 20 bp", envs, cands)
    matrix(fams[4], "6. S4: candidate minus exposure-matched constant, small account", envs, cands)
    matrix(
        fams[5],
        "7. S5: candidate minus its own weights on another path (timing information), 5 bp",
        envs,
        cands,
    )

    # attribution
    w("## 8. Attribution of the gap to buy-and-hold, 5 bp (pp a year)\n")
    w(
        "Exposure = exposure-matched constant minus buy-and-hold. No-information trading = shuffled "
        "weights minus the matched constant (variance drag and costs of moving the position without "
        "timing value). Timing = candidate minus its shuffled weights. The three add up to the "
        "candidate's gap to buy-and-hold. Costs = candidate's cost drag at 5 bp minus at 0 bp.\n"
    )
    w("| Policy | Environment | Gross | Total | Exposure | No-info trading | Timing | Costs |")
    w("|---|---|---:|---:|---:|---:|---:|---:|")
    attr = {}
    for lab in cands:
        for e in envs:
            c5 = rows[e]["k5"]["candidates"][lab]
            c0 = rows[e]["k0"]["candidates"][lab]
            bh = rows[e]["k5"]["buy_hold"]["summary"]["log_growth"]
            cand = c5["summary"]["log_growth"]
            me = c5["matched_exposure"]["log_growth"]
            sh = c5["shuffled"]["log_growth"]
            costs = c5["summary"]["cost_drag"] - c0["summary"]["cost_drag"]
            attr[(lab, e)] = (cand - bh, me - bh, sh - me, cand - sh, costs)
            w(
                f"| {lab} | {ENV_SHORT[e]} | {c5['summary']['gross']:.2f} | {pp(cand - bh)} | {pp(me - bh)} | "
                f"{pp(sh - me)} | {pp(cand - sh)} | {100 * costs:.2f} |"
            )
    w("")

    # risk
    w("## 9. Risk: candidate minus buy-and-hold, 5 bp (maximum drawdown and daily 5% ES, pp)\n")
    w("| Policy | " + " | ".join(ENV_SHORT[e] for e in envs) + " |")
    w("|---|" + "---:|" * len(envs))
    for lab in cands:
        cells = []
        for e in envs:
            v = rows[e]["k5"]["candidates"][lab]["vs_bh"]
            cells.append(f"{100 * v['max_dd']['mean']:+.1f} / {100 * v['es05_daily']['mean']:+.2f}")
        w(f"| {lab} | " + " | ".join(cells) + " |")
    w("")
    w("Probability of underperforming buy-and-hold over ten years (share of paths, 5 bp):\n")
    w("| Policy | " + " | ".join(ENV_SHORT[e] for e in envs) + " |")
    w("|---|" + "---:|" * len(envs))
    for lab in cands:
        w(
            f"| {lab} | "
            + " | ".join(
                f"{rows[e]['k5']['candidates'][lab]['vs_bh']['log_growth']['p_under']:.2f}" for e in envs
            )
            + " |"
        )
    w("")

    # episodes
    w("## 10. Exit episodes, 5 bp\n")
    w(
        "Exits a year; share of time out; whipsaw share (closed episodes bought back above the exit); "
        "missed recovery and avoided loss (pp a year of log price move while out); churn share "
        "(re-exit within 10 sessions of a re-entry).\n"
    )
    w("| Policy | Environment | Exits/yr | Out | Whipsaw | Missed | Avoided | Net avoided | Churn |")
    w("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for lab in cands:
        for e in ("iid_drift", "trend_strong", "mean_reversion", "regime_bear", "v_recovery", "impairment"):
            ep = rows[e]["k5"]["candidates"][lab].get("episodes")
            if not ep or not ep.get("n"):
                continue
            w(
                f"| {lab} | {ENV_SHORT[e]} | {ep['exits_per_year']:.2f} | {ep['out_frac']:.2f} | "
                f"{ep['whipsaw_frac'] if ep['whipsaw_frac'] is not None else float('nan'):.2f} | "
                f"{100 * ep['missed_recovery_per_year']:.2f} | {100 * ep['avoided_loss_per_year']:.2f} | "
                f"{100 * (ep['avoided_loss_per_year'] - ep['missed_recovery_per_year']):+.2f} | {ep['churn_frac']:.2f} |"
            )
    w("")

    # decomposition grid
    w("## 11. Exit x re-entry grid (descriptive, 1,000 paths, 5 bp)\n")
    w(
        "Share of the variance of (policy minus exposure-matched) growth across the 13 x 7 full-exit "
        "grid explained by the exit rule, the re-entry rule and their interaction; then the same "
        "without immediate re-entry; then partial (cut half) minus full liquidation, both with "
        "recovery re-entry, mean over 13 exits (pp, vs matched exposure) and how many exits favour "
        "partial.\n"
    )
    w(
        "| Environment | Exit | Re-entry | Interaction | Exit (no immediate) | Re-entry (no immediate) | Partial − full | Exits favouring partial |"
    )
    w("|---|---:|---:|---:|---:|---:|---:|---:|")
    exits = [e.label for e in C.EXITS]
    rents = [r.label for r in C.REENTRIES]
    dec_rows = {r["env"]: r for r in dec["results"]}
    for e in envs:
        P = dec_rows[e]["policies"]
        M = np.array(
            [
                [P[f"{a}+{b}"]["log_growth"] - P[f"{a}+{b}"]["matched_exposure_lg"] for b in rents]
                for a in exits
            ]
        )

        def shares(M):
            g = M.mean()
            a = M.mean(1) - g
            b = M.mean(0) - g
            ss = ((M - g) ** 2).sum()
            sa = M.shape[1] * (a**2).sum() / ss
            sb = M.shape[0] * (b**2).sum() / ss
            return sa, sb, 1 - sa - sb

        sa, sb, si = shares(M)
        ia = rents.index("re_immediate")
        sa2, sb2, _ = shares(np.delete(M, ia, axis=1))
        diffs = []
        for a in exits:
            f = P[f"{a}+re_recover+0%"]
            p = P[f"{a}_cut0.5+re_recover+0%"]
            diffs.append(
                (p["log_growth"] - p["matched_exposure_lg"]) - (f["log_growth"] - f["matched_exposure_lg"])
            )
        w(
            f"| {ENV_SHORT[e]} | {sa:.0%} | {sb:.0%} | {si:.0%} | {sa2:.0%} | {sb2:.0%} | "
            f"{100 * np.mean(diffs):+.2f} | {sum(d > 0 for d in diffs)}/13 |"
        )
    w("")

    # 2C
    sfams = [f for f in fams if f.startswith(("P2", "S6", "S7"))]
    senvs = []
    for r in sig["results"]:
        if r["env"] not in senvs:
            senvs.append(r["env"])
    w("## 12. P2 primary: breakdown response minus continuing, design skill, 5 bp\n")
    fam = tests["families"][sfams[0]]
    w("| Environment | " + " | ".join(K.SIG_TESTED) + " | oracle |")
    w("|---|" + "---:|" * (len(K.SIG_TESTED) + 1))
    srow = {(r["env"], r["mu0_mult"]): r for r in sig["results"]}
    for e in senvs:
        orc = srow[(e, 1.0)]["policies"]["oracle_fallback"]["vs_continue"]["log_growth"]["mean"]
        w(
            f"| {e} | "
            + " | ".join(
                f"{pp(fam[f'{lab} | {e}']['mean'])} {cls_code(fam[f'{lab} | {e}']['class'])}"
                for lab in K.SIG_TESTED
            )
            + f" | {pp(orc)} |"
        )
    w("")
    for f in sfams[1:]:
        fam = tests["families"][f]
        w(f"## {f}\n")
        w("| Environment | " + " | ".join(K.SIG_TESTED) + " |")
        w("|---|" + "---:|" * len(K.SIG_TESTED))
        for e in senvs:
            w(
                f"| {e} | "
                + " | ".join(
                    f"{pp(fam[f'{lab} | {e}']['mean'])} {cls_code(fam[f'{lab} | {e}']['class'])}"
                    for lab in K.SIG_TESTED
                )
                + " |"
            )
        w("")
    w("## 13. Detection statistics, design skill\n")
    w(
        "False alarm = share of paths with an alarm before the break (intact paths: in ten years). "
        "Detected = share of broken paths alarmed after the break. Delay and recovery delay in "
        "sessions (median). For gradual rules 'alarmed' means the active part is scaled below half.\n"
    )
    w(
        "| Environment | Policy | False alarm | Detected | Delay | Recovery delay | Never resumed | Alarmed while intact |"
    )
    w("|---|---|---:|---:|---:|---:|---:|---:|")

    def f2(x, fmt="{:.2f}"):
        return "–" if x is None else fmt.format(x)

    for e in senvs:
        if not e.endswith(("ic0.05", "ic0.1")):
            continue
        for lab in K.SIG_TESTED:
            d = srow[(e, 1.0)]["policies"][lab]["detection"]
            w(
                f"| {e} | {lab} | {f2(d.get('false_alarm'))} | {f2(d.get('detected'))} | {f2(d.get('delay_median'), '{:.0f}')} | "
                f"{f2(d.get('recovery_delay_median'), '{:.0f}')} | {f2(d.get('never_resumed'))} | {f2(d.get('alarmed_while_intact'))} |"
            )
    w("")
    w("## 14. Calibrated thresholds\n")
    seen = set()
    for r in sig["results"]:
        key = (r["ic"], r["mu0_mult"])
        if key in seen:
            continue
        seen.add(key)
        w(
            f"- IC {r['ic']:g}, assumed skill x{r['mu0_mult']:g}: "
            + ", ".join(f"{k} {v:.3g}" for k, v in r["thresholds"].items())
        )
    (RES / "confirm_tables.md").write_text("\n".join(L) + "\n")
    print("wrote confirm_tables.md")
    return attr


# ------------------------------------------------------------------ figures
def save(fig, name, note, top=1.0):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.text(0.01, 0.005, note, fontsize=7.5, color=INK2, ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.03, 1, top))
    fig.savefig(FIG / name, dpi=150)
    plt.close(fig)
    print("wrote", name)


CONF = "Synthetic, frozen confirmation (exp2-confirmation-v1)."


def fig_p1_heatmap():
    tests = load("confirm_tests.json")
    fam = tests["families"][next(iter(tests["families"]))]
    envs, cands = list(K.AB_ENVS), list(K.AB_CANDIDATES)
    M = np.array([[100 * fam[f"{c} | {e}"]["mean"] for e in envs] for c in cands])
    lim = 4.0
    fig, ax = plt.subplots(figsize=(11, 5.6))
    ax.grid(False)
    im = ax.imshow(np.clip(M, -lim, lim), cmap=DIVERGING, vmin=-lim, vmax=lim, aspect="auto")
    for i, c in enumerate(cands):
        for j, e in enumerate(envs):
            t = fam[f"{c} | {e}"]
            ax.text(
                j,
                i,
                f"{M[i, j]:+.1f}\n{cls_code(t['class'])}",
                ha="center",
                va="center",
                fontsize=7,
                color=INK,
            )
    ax.set_xticks(range(len(envs)), [ENV_SHORT[e] for e in envs], rotation=35, ha="right")
    ax.set_yticks(range(len(cands)), cands)
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
    cb.set_label("pp a year vs exposure-matched constant (clipped at ±4)", color=INK2)
    ax.set_title(
        "Exit policies against a constant position of the same average exposure, 5 bp", loc="left", color=INK
    )
    save(
        fig,
        "fig1_p1_vs_matched_exposure.png",
        CONF
        + " 2,000 paired paths per environment. B/W better/worse by ≥0.25 pp (Holm), = equivalent, b/w below margin, ? inconclusive.",
    )


def fig_attribution(attr):
    envs = ["iid_drift", "trend_strong", "mean_reversion", "regime_bear"]
    cands = [
        "trendsma200+re_trendsma200",
        "trailing10%+re_cooldown21d",
        "trailing10%+re_immediate",
        "ddcap20%_m3",
    ]
    short = ["SMA200 filter", "trailing 10%, cooldown", "trailing 10%, immediate", "drawdown cap 20%"]
    fig, axes = plt.subplots(1, 4, figsize=(12, 4.2), sharey=True)
    parts = ["Exposure", "No-information trading", "Timing"]
    col = [S[0], S[1], S[2]]
    for ax, e in zip(axes, envs, strict=True):
        x = np.arange(len(cands))
        for k in range(3):
            ax.bar(
                x + (k - 1) * 0.26,
                [100 * attr[(c, e)][k + 1] for c in cands],
                0.24,
                color=col[k],
                label=parts[k] if e == envs[0] else None,
                edgecolor=SURF,
                linewidth=1,
            )
        ax.scatter(
            x,
            [100 * attr[(c, e)][0] for c in cands],
            color=INK,
            s=28,
            zorder=3,
            marker="D",
            label="Total vs buy-and-hold" if e == envs[0] else None,
        )
        ax.axhline(0, color=BASE, lw=1)
        ax.set_xticks(x, short, rotation=30, ha="right", fontsize=8)
        ax.set_title(ENV_SHORT[e], loc="left", fontsize=10)
    axes[0].set_ylabel("pp a year")
    fig.legend(loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.0), frameon=False)
    save(
        fig,
        "fig2_attribution.png",
        CONF + " Gap to buy-and-hold = exposure + trading without information + timing, 5 bp.",
        top=0.92,
    )


def fig_persistence():
    d = json.loads((RES / "explore_sweep.json").read_text())
    pts = [r for r in d["results"] if r["env"].startswith("trend_")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    labs = [
        ("trendsma200+re_trendsma200", "SMA200 filter"),
        ("trailing10%+re_recover+0%", "trailing 10%, re-enter above exit"),
        ("fixed10%+re_cooldown21d", "fixed 10%, cooldown"),
    ]
    for ax, k in zip(axes, ("5.0", "20.0"), strict=True):
        for i, (lab, name) in enumerate(labs):
            xs = [r["monthly_autocorr"] for r in pts]
            ys = [100 * r["costs"][k][lab]["vs_bh"]["log_growth"]["mean"] for r in pts]
            ax.scatter(xs, ys, color=S[i], s=22, label=name, edgecolor=SURF, linewidth=0.8, zorder=3)
        ax.axhline(0, color=BASE, lw=1)
        ax.set_xlabel("monthly return autocorrelation of the environment")
        ax.set_title(f"{float(k):g} bp one way", loc="left")
    axes[0].set_ylabel("pp a year vs buy-and-hold")
    axes[0].legend(loc="upper left")
    save(
        fig,
        "fig3_persistence_needed.png",
        "Synthetic, exploratory: 20 trend settings, 400 paths each, seed 31227001. Not confirmation evidence.",
    )


def fig_breakdown():
    sig = load("confirm_signal.json")
    rows = [r for r in sig["results"] if r["mu0_mult"] == 1.0 and r["ic"] == 0.05]
    kinds = [r["kind"] for r in rows]
    labs = ["oracle_fallback", "active_dd_fallback", "cusum_fallback", "cusum_suspend", "bayes252_gradual"]
    names = [
        "oracle (knows the break)",
        "active drawdown, fallback",
        "CUSUM, fallback",
        "CUSUM, suspend",
        "Bayes, gradual",
    ]
    fig, ax = plt.subplots(figsize=(11, 4.4))
    x = np.arange(len(kinds))
    wdt = 0.16
    for i, lab in enumerate(labs):
        ax.bar(
            x + (i - 2) * wdt,
            [100 * r["policies"][lab]["vs_continue"]["log_growth"]["mean"] for r in rows],
            wdt * 0.92,
            color=S[i],
            label=names[i],
            edgecolor=SURF,
            linewidth=1,
        )
    ax.axhline(0, color=BASE, lw=1)
    ax.set_xticks(x, [k.replace("_", " ") for k in kinds])
    ax.set_ylabel("pp a year vs continuing")
    ax.set_title("Breakdown responses against simply continuing, forecast IC 0.05", loc="left")
    ax.legend(ncol=3, loc="upper left")
    save(
        fig,
        "fig4_breakdown_responses.png",
        CONF
        + f" {sig['paths']} paired paths per kind, 5 bp, thresholds set for a 20% chance of a false alarm in ten intact years.",
    )


TRADEOFF_NAMES = {
    "cusum_fallback": "CUSUM (fallback or suspend)",
    "rollmean252_fallback": "rolling 1-year mean",
    "active_dd_fallback": "active-P&L drawdown",
    "bayes252_gradual": "Bayesian 1-year, gradual",
    "bocpd_gradual": "change-point (BOCPD), gradual",
}


def fig_tradeoff():
    sig = load("confirm_signal.json")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, kind in zip(axes, ("vanish", "invert"), strict=True):
        for i, lab in enumerate(K.SIG_TESTED):
            if lab == "cusum_suspend":
                continue  # same detector as cusum_fallback, so the same points
            xs, ys = [], []
            for ic in K.SIG_ICS:
                r = next(
                    r for r in sig["results"] if r["kind"] == kind and r["ic"] == ic and r["mu0_mult"] == 1.0
                )
                n = next(
                    r
                    for r in sig["results"]
                    if r["kind"] == "none" and r["ic"] == ic and r["mu0_mult"] == 1.0
                )
                d = r["policies"][lab]["detection"].get("delay_median")
                xs.append(n["policies"][lab]["detection"]["false_alarm"])
                ys.append(np.nan if d is None else d)
            ax.plot(xs, ys, "o-", color=S[i], ms=5, lw=1.2, label=TRADEOFF_NAMES[lab])
        ax.set_xlabel("false-alarm share on intact paths (ten years)")
        ax.set_title(
            f"Signal {'vanishes' if kind == 'vanish' else 'inverts'}: median detection delay", loc="left"
        )
    axes[0].set_ylabel("sessions after the break")
    axes[0].legend(fontsize=7.5)
    save(
        fig,
        "fig5_delay_vs_false_alarm.png",
        CONF + " Points are IC 0.02, 0.05, 0.10 (delay falls as IC rises). Design skill.",
    )


def _pick(diff, q):
    return int(np.argsort(diff)[int(q * (len(diff) - 1))])


def fig_trajectories():
    pols = {p.label: p for p in C.grid_policies()}
    cases = [
        ("trend_strong", "trendsma200+re_trendsma200", 0.5, "Strong trend, SMA200 filter\nmedian path"),
        (
            "trend_strong",
            "trendsma200+re_trendsma200",
            0.1,
            "Strong trend, SMA200 filter\n10th-percentile path",
        ),
        ("mean_reversion", "trendsma200+re_trendsma200", 0.5, "Mean reversion, SMA200 filter\nmedian path"),
        (
            "iid_drift",
            "trailing10%+re_immediate",
            0.5,
            "IID with drift, trailing 10%, immediate re-entry\nmedian path",
        ),
    ]
    fig, axes = plt.subplots(3, 4, figsize=(14, 7.5), sharex=True, gridspec_kw={"height_ratios": [2, 1, 1.4]})
    for j, (env, lab, q, title) in enumerate(cases):
        arr, _ = E.generate(C.ENVS[env], SEED_ILLUSTRATION + j, 200)
        o = D.Obs.build(arr.close[:, :, 0])
        w = pols[lab].weights(o, C.START)
        cfg = C.sim_cfg(5.0)
        rc = C.execute(arr, w, cfg)
        g = float(np.mean(w[:, C.START :]))
        wc = np.full_like(w, g)
        wc[:, : C.START] = 0
        rk = C.execute(arr, wc, cfg)
        diff = C.per_path(rc)["log_growth"] - C.per_path(rk)["log_growth"]
        p = _pick(diff, q)
        t = (np.arange(arr.close.shape[1]) - C.START) / 252
        sl = slice(C.START, None)
        ax = axes[0, j]
        ax.plot(t[sl], arr.close[p, sl, 0] / arr.close[p, C.START, 0], color=INK2, lw=1.2)
        out = w[p, sl] < 0.5
        ax.fill_between(
            t[sl], 0, 1, where=out, transform=ax.get_xaxis_transform(), color=S[1], alpha=0.15, lw=0
        )
        ax.set_title(title, loc="left", fontsize=8.5)
        axes[1, j].plot(t[sl], w[p, sl], color=S[0], lw=1.2)
        axes[1, j].set_ylim(-0.05, 1.05)
        rel = rc.wealth[p] / rk.wealth[p]  # wealth starts at the first evaluated close
        axes[2, j].plot(t[sl], rel, color=S[2], lw=1.5)
        axes[2, j].axhline(1, color=BASE, lw=1)
        axes[2, j].set_xlabel("years")
        axes[2, j].text(
            0.98,
            0.06,
            f"{100 * diff[p]:+.1f} pp a year",
            transform=axes[2, j].transAxes,
            fontsize=8,
            color=INK,
            ha="right",
            bbox={"fc": SURF, "ec": "none", "pad": 1.5},
        )
    axes[0, 0].set_ylabel("price, start = 1\n(out of market shaded)")
    axes[1, 0].set_ylabel("weight")
    axes[2, 0].set_ylabel("wealth vs same-exposure\nconstant")
    save(
        fig,
        "fig6_trajectories_exits.png",
        f"Illustration only: paths picked by percentile of the paired difference among 200 paths, seed {SEED_ILLUSTRATION}+i, 5 bp. Not evidence.",
    )


def fig_trajectories_breakdown():
    sig = load("confirm_signal.json")
    cases = [
        ("invert", 0.1, "active_dd_fallback", "Signal inverts (IC 0.10): active-drawdown fallback"),
        ("none", 0.1, "active_dd_fallback", "Signal intact (IC 0.10): a false alarm"),
        ("temporary", 0.1, "cusum_fallback", "Temporary failure (IC 0.10): CUSUM fallback"),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(13, 5.6), sharex=True)
    for j, (kind, ic, lab, title) in enumerate(cases):
        thr = next(r["thresholds"] for r in sig["results"] if r["ic"] == ic and r["mu0_mult"] == 1.0)
        tab = K._sig_policy_table(thr)
        arr, truth = E.generate(C.signal_env(kind, ic), SEED_ILLUSTRATION + 10 + j, 200)
        si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
        w, state = tab[lab].weights(si, C.START, ic, loading=truth.loading)
        w0, _ = tab["continue"].weights(si, C.START, ic, loading=truth.loading)
        cfg = C.sim_cfg(5.0)
        diff = (
            C.per_path(C.execute(arr, w, cfg))["log_growth"]
            - C.per_path(C.execute(arr, w0, cfg))["log_growth"]
        )
        al = state > 0.5
        broken = truth.loading < 1.0 - 1e-9
        if kind == "none":
            ok = al[:, C.START :].any(1)
        else:  # an alarm raised while the signal is actually broken
            ok = (al & broken)[:, C.START :].any(1)
        cand = np.where(ok)[0] if ok.any() else np.arange(len(diff))
        p = int(cand[np.argsort(diff[cand])[len(cand) // 2]])
        t = (np.arange(arr.close.shape[1]) - C.START) / 252
        sl = slice(C.START, None)
        ax = axes[0, j]
        ax.fill_between(
            t[sl], 0, 1, where=broken[p, sl], transform=ax.get_xaxis_transform(), color=INK2, alpha=0.12, lw=0
        )
        ax.fill_between(
            t[sl], 0, 0.06, where=al[p, sl], transform=ax.get_xaxis_transform(), color=S[1], alpha=0.9, lw=0
        )
        ax.plot(t[sl], np.cumsum(si.u[p, sl]), color=S[0], lw=1.3)
        ax.set_title(
            f"{title}\n{100 * diff[p]:+.2f} pp a year vs continuing on this path", loc="left", fontsize=8.5
        )
        axes[1, j].plot(t[sl], w0[p, sl], color=BASE, lw=0.8, label="continue")
        axes[1, j].plot(t[sl], w[p, sl], color=S[0], lw=1.1, label="with breakdown response")
        axes[1, j].set_xlabel("years")
    axes[0, 0].set_ylabel("cumulative skill Σ z·r/σ\n(gray: signal broken; orange: alarm)")
    axes[1, 0].set_ylabel("weight")
    h, lab_ = axes[1, 0].get_legend_handles_labels()
    fig.legend(h, lab_, loc="lower right", bbox_to_anchor=(0.99, 0.0), ncol=2, fontsize=8)
    save(
        fig,
        "fig7_trajectories_breakdown.png",
        f"Illustration only: median path among alarmed paths, 200 paths, seed {SEED_ILLUSTRATION}+10+i, 5 bp. The true break is never seen by the trader.",
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["tables", "figures", "all"])
    a = ap.parse_args()
    attr = tables() if a.what in ("tables", "all", "figures") else None
    if a.what in ("figures", "all"):
        fig_p1_heatmap()
        fig_attribution(attr)
        fig_persistence()
        fig_breakdown()
        fig_tradeoff()
        fig_trajectories()
        fig_trajectories_breakdown()


if __name__ == "__main__":
    main()
