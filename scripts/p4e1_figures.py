"""Phase 4 Experiment 1: figures 1-10 (brief section 17).

Figures 1-6 are drawn from the exploration output (``docs/phase4/exp1/results/exploration.json``).
Figures 7 and 8 are constructed single-asset illustrations (labelled as such on the figure).
Figures 9 and 10 re-run a small number of exploration paths (seed 20261227, paths 0-399) to get
time series; they are exploratory illustrations, not confirmation evidence.

    uv run --frozen python scripts/p4e1_figures.py
"""

# ruff: noqa: RUF001, E501
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p4e1_explore as X

from pts.portfolio.position import arrays, sim, targets
from pts.portfolio.position import managers as M

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/phase4/exp1/results"
OUT = ROOT / "docs/phase4/exp1/figures"

# validated default palette (dataviz skill), light mode, fixed slot order
S = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
plt.rcParams.update(
    {
        "figure.facecolor": SURF,
        "axes.facecolor": SURF,
        "axes.edgecolor": INK2,
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "text.color": INK,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 10,
        "lines.linewidth": 2,
        "legend.frameon": False,
    }
)


def rows(stage, label=None, env=None):
    d = json.loads((RES / "exploration.json").read_text())
    return [
        r
        for r in d["rows"]
        if r["stage"] == stage and (label is None or r["label"] == label) and (env is None or r["env"] == env)
    ]


def lg(r, p, k="log_growth"):
    return 100 * r["policies"][p]["summary"][k] if k != "turnover" else r["policies"][p]["summary"][k]


def save(fig, name, note):
    fig.text(0.01, 0.005, note, fontsize=7.5, color=INK2, ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT / name, dpi=150)
    plt.close(fig)
    print("wrote", name)


EXPL = "Synthetic, exploratory: 300 paired paths per point, seed 20261227. Not confirmation evidence."
ALPHAS = [0.05, 0.1, 0.2, 0.33, 0.5, 0.75, 1.0]
COSTS = [0, 1, 5, 10, 20]


def speed_series(env, key):
    out = {}
    for r in rows("b2", "speed", env):
        ys = [lg(r, f"B partial {a}", key) if a < 1 else lg(r, "A1 immediate daily", key) for a in ALPHAS]
        out[r["cost_bp"]] = ys
    return out


def fig1_2():
    for key, name, ylab, title in (
        (
            "log_growth",
            "fig01_net_growth_vs_speed.png",
            "Annual log growth (%)",
            "Net growth against adjustment speed",
        ),
        (
            "cost_drag",
            "fig02_cost_vs_speed.png",
            "Annual cost drag (%)",
            "Trading cost against adjustment speed",
        ),
    ):
        ser = speed_series("hl5", key)
        fig, ax = plt.subplots(figsize=(7.2, 4.4))
        for i, c in enumerate(COSTS):
            ys = ser[c]
            ax.plot(ALPHAS, ys, color=S[i], marker="o", ms=4)
            ax.annotate(
                f"{c} bp",
                (ALPHAS[-1], ys[-1]),
                xytext=(6, 0),
                textcoords="offset points",
                color=INK,
                fontsize=9,
                va="center",
            )
        ax.set_xscale("log")
        ax.set_xticks(ALPHAS, [str(a) for a in ALPHAS])
        ax.minorticks_off()
        if key == "log_growth":
            ax.set_ylim(-30, 14)
            ax.axhline(0, color=INK2, lw=1)
        ax.set_xlabel("Partial-adjustment speed alpha (1.0 = full daily adjustment)")
        ax.set_ylabel(ylab)
        ax.set_title(f"{title}: signal half-life 5 sessions, capped linear target", loc="left", fontsize=11)
        ax.set_xlim(0.045, 1.6)
        save(fig, name, EXPL + " Costs are one-way, per unit traded.")


def fig3():
    hls = [1, 5, 20, 60, 120]
    pols = [
        ("A1 immediate daily", "daily, full"),
        ("B partial 0.2", "partial 0.2"),
        ("A5 immediate weekly", "weekly, full"),
        ("A21 immediate monthly", "monthly, full"),
    ]
    by = {r["env"]: r for r in rows("b2", "speed") if r["cost_bp"] == 5}
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for i, (p, lab) in enumerate(pols):
        ys = [by[f"hl{h}"]["policies"][p]["summary"]["turnover"] for h in hls]
        ax.plot(hls, ys, color=S[i], marker="o", ms=4)
        ax.annotate(
            lab, (hls[-1], ys[-1]), xytext=(6, 0), textcoords="offset points", fontsize=9, va="center"
        )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks(hls, [str(h) for h in hls])
    ax.set_yticks([10, 20, 50, 100, 200], ["10", "20", "50", "100", "200"])
    ax.minorticks_off()
    ax.set_xlim(0.8, 260)
    ax.set_xlabel("Half-life of the true signal (sessions)")
    ax.set_ylabel("Turnover (× wealth a year, log scale)")
    ax.set_title(
        "Turnover barely falls as the signal slows: forecast noise keeps it high", loc="left", fontsize=11
    )
    save(
        fig, "fig03_turnover_vs_half_life.png", EXPL + " 5 bp. Forecast noise 1.5× the signal in every cell."
    )


FAMILY = [
    ("Immediate and partial", lambda p: p.startswith(("A", "B"))),
    ("Bands and benefit rules", lambda p: p.startswith(("C", "D", "E", "I", "band"))),
    ("Forecast smoothing", lambda p: p.startswith("F forecast")),
]


def _fam(p):
    for i, (_n, f) in enumerate(FAMILY):
        if f(p):
            return i
    return None


def fig4_6():
    r = next(x for x in rows("b1", env="base") if x["cost_bp"] == 5)
    pts = []
    for p, v in r["policies"].items():
        f = _fam(p)
        if f is None or "ORACLE" in p:
            continue
        s = v["summary"]
        pts.append((p, f, s["turnover"], 100 * s["pred_capture"], 100 * s["log_growth"], 100 * s["max_dd"]))
    label = {
        "A1 immediate daily": "daily",
        "A5 immediate weekly": "weekly (Phase 3)",
        "A21 immediate monthly": "monthly",
        "F forecast EWMA 5 + B partial 0.5": "forecast EWMA 5 + partial 0.5",
        "F forecast EWMA 5": "forecast EWMA 5",
        "D band abs 0.05 to boundary": "band 5 pp to boundary",
        "B partial 0.2": "partial 0.2",
    }
    # figure 4: capture vs turnover
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    for i, (n, _f) in enumerate(FAMILY):
        q = [x for x in pts if x[1] == i]
        ax.scatter(
            [x[2] for x in q],
            [x[3] for x in q],
            s=36,
            color=S[i],
            edgecolor=SURF,
            linewidth=1,
            label=n,
            zorder=3,
        )
    for x in pts:
        if x[0] in label:
            ax.annotate(
                label[x[0]], (x[2], x[3]), xytext=(5, 4), textcoords="offset points", fontsize=8, color=INK
            )
    ax.set_xscale("log")
    ax.set_xticks([10, 20, 50, 100, 200], ["10", "20", "50", "100", "200"])
    ax.minorticks_off()
    ax.set_xlabel("Turnover (× wealth a year, log scale)")
    ax.set_ylabel("Predictable return captured (% a year)")
    ax.set_title(
        "Forecast smoothing captures more of the signal per unit of trading", loc="left", fontsize=11
    )
    ax.legend(loc="upper left", fontsize=8.5)
    save(
        fig,
        "fig04_capture_vs_turnover.png",
        EXPL + " Base, 5 bp. Capture uses the latent return.",
    )
    # figure 6: risk, return, turnover (turnover shown as marker area)
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    for i, (n, _f) in enumerate(FAMILY):
        q = [x for x in pts if x[1] == i]
        ax.scatter(
            [x[5] for x in q],
            [x[4] for x in q],
            s=[8 + 1.2 * x[2] for x in q],
            color=S[i],
            alpha=0.85,
            edgecolor=SURF,
            linewidth=1,
            label=n,
            zorder=5 - i,
        )
    for x in pts:
        if x[0] in label:
            dy = -10 if "partial 0.5" in x[0] else 3
            ax.annotate(label[x[0]], (x[5], x[4]), xytext=(6, dy), textcoords="offset points", fontsize=8)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xlabel("Mean maximum drawdown (%)")
    ax.set_ylabel("Annual log growth (%)")
    ax.set_title(
        "Risk, return and turnover at 5 bp (marker area grows with turnover)", loc="left", fontsize=11
    )
    ax.legend(loc="lower left", fontsize=8.5)
    save(
        fig,
        "fig06_risk_return_turnover.png",
        EXPL + " Base, 5 bp.",
    )


def fig5():
    ser = speed_series("hl5", "log_growth")
    costs = [0, 1, 5, 10, 20, 50]
    Z = np.array([ser[c] for c in costs])
    lim = 30
    cmap = LinearSegmentedColormap.from_list("div", ["#ec4647", "#efefef", "#257de0"])
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    ax.imshow(np.clip(Z, -lim, lim), cmap=cmap, vmin=-lim, vmax=lim, aspect="auto")
    for i in range(Z.shape[0]):
        best = int(np.argmax(Z[i]))
        for j in range(Z.shape[1]):
            ax.text(
                j,
                i,
                f"{Z[i, j]:.1f}",
                ha="center",
                va="center",
                fontsize=8.5,
                color=INK,
                fontweight="bold" if j == best else "normal",
            )
    ax.set_xticks(range(len(ALPHAS)), [str(a) for a in ALPHAS])
    ax.set_yticks(range(len(costs)), [f"{c} bp" for c in costs])
    ax.set_xlabel("Partial-adjustment speed alpha (1.0 = full daily)")
    ax.set_ylabel("One-way cost")
    ax.grid(False)
    ax.set_title(
        "Annual log growth (%) by cost and speed; best speed per row in bold", loc="left", fontsize=11
    )
    save(
        fig,
        "fig05_cost_speed_surface.png",
        EXPL + " Half-life 5. Blue gain, red loss.",
    )


def _illustration(target, rules):
    out = {}
    for name, rule in rules.items():
        w, ws = 0.0, []
        for t, tg in enumerate(target):
            w = rule(t, w, tg)
            ws.append(w)
        out[name] = np.array(ws)
    return out


def fig7_8():
    rng = np.random.default_rng(7)
    n = 120
    sig = np.zeros(n)
    for t in range(1, n):
        sig[t] = 0.9 * sig[t - 1] + rng.normal(0, 0.03)
    noisy = np.clip(0.12 + sig + rng.normal(0, 0.035, n), 0, 0.25)

    def band(b):
        def f(_t, w, tg):
            if abs(w - tg) <= b:
                return w
            return tg - b if w < tg else tg + b

        return f

    rules = {
        "target (noisy)": lambda _t, _w, tg: tg,
        "partial 0.2": lambda _t, w, tg: w + 0.2 * (tg - w),
        "band 5 pp, to boundary": band(0.05),
        "weekly, full": lambda t, w, tg: tg if t % 5 == 0 else w,
    }
    out = _illustration(noisy, rules)
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.fill_between(range(n), 100 * (noisy - 0.05), 100 * (noisy + 0.05), color=S[0], alpha=0.10, lw=0)
    for i, (k, v) in enumerate(out.items()):
        ax.plot(
            range(n),
            100 * v,
            color=INK2 if i == 0 else S[i],
            lw=1.2 if i == 0 else 2,
            ls=":" if i == 0 else "-",
            label=k,
        )
    ax.set_xlabel("Session")
    ax.set_ylabel("Weight in one asset (%)")
    ax.set_title(
        "No-trade band around a noisy target: the band follows the noise, only later", loc="left", fontsize=11
    )
    ax.legend(loc="upper right", fontsize=8.5, ncol=2)
    save(
        fig,
        "fig07_no_trade_region.png",
        "Constructed illustration, one asset, no prices or costs: shows the rule mechanics only. Shaded: ±5 pp around the target.",
    )
    # figure 8: step change in target from 0 to 20% at session 10
    step = np.where(np.arange(60) >= 10, 0.20, 0.0)
    rules8 = {
        "target": lambda _t, _w, tg: tg,
        "partial 0.2 (5 bp rule)": lambda _t, w, tg: w + 0.2 * (tg - w),
        "partial 0.1 (20 bp rule)": lambda _t, w, tg: w + 0.1 * (tg - w),
        "band 5 pp, to boundary": band(0.05),
        "weekly, full (offset 3)": lambda t, w, tg: tg if t % 5 == 3 else w,
    }
    out = _illustration(step, rules8)
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    for i, (k, v) in enumerate(out.items()):
        ax.plot(
            range(60),
            100 * v,
            color=INK2 if i == 0 else S[i - 1],
            lw=1.2 if i == 0 else 2,
            ls=":" if i == 0 else "-",
            drawstyle="steps-post",
            label=k,
        )
    ax.set_xlabel("Session (target jumps from 0% to 20% at session 10)")
    ax.set_ylabel("Weight (%)")
    ax.set_title("Response to a sudden target change", loc="left", fontsize=11)
    ax.legend(loc="lower right", fontsize=8.5)
    save(
        fig,
        "fig08_sudden_target_change.png",
        "Constructed illustration. Partial 0.2 reaches 90% of the move after 11 sessions, partial 0.1 after 22; the band stops 5 pp short.",
    )


PAIRS = {
    "weekly, full (Phase 3)": lambda: (M.Policy("A5", M.Immediate(), decide_every=5), None),
    "monthly, full": lambda: (M.Policy("A21", M.Immediate(), decide_every=21), None),
    "partial 0.1": lambda: (M.Policy("B.1", M.Partial(0.1)), None),
    "forecast EWMA 5 + partial 0.5": lambda: (M.Policy("FB", M.Partial(0.5), M.ForecastEWMA(5)), None),
    "daily, full": lambda: (M.Policy("A1", M.Immediate()), None),
    "band 5 pp to boundary": lambda: (M.Policy("D", M.Band(0.05, "abs", "boundary")), None),
}


def _runs(env, cost, names, n=400):
    spec = X.env(env)
    arr = arrays.build(spec, 20261227, range(n), cache=False)
    cfg = sim.SimConfig(k_real_bps=cost)
    est = sim.estimates(arr, cfg)
    out = {}
    for k in names:
        pol, _ = PAIRS[k]()
        out[k] = sim.run(arr, pol, targets.CappedLinear(), cfg, est=est, oracle_phi=spec.signal.persistence)
    return out


def fig9():
    names = ["weekly, full (Phase 3)", "monthly, full", "partial 0.1", "forecast EWMA 5 + partial 0.5"]
    rs = _runs("signal_vanishes", 20, names)
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for i, k in enumerate(names):
        lr = np.log1p(rs[k].ret).mean(0)
        ax.plot(252 + np.arange(lr.size), 100 * np.cumsum(lr), color=S[i])
        ax.annotate(
            k,
            (252 + lr.size - 1, 100 * np.cumsum(lr)[-1]),
            xytext=(4, 0),
            textcoords="offset points",
            fontsize=8.5,
            va="center",
        )
    ax.axvline(630, color=INK2, lw=1, ls="--")
    ax.text(640, ax.get_ylim()[0] + 0.5, "signal disappears", fontsize=8.5, color=INK2, va="bottom")
    ax.set_xlim(250, 1300)
    ax.set_xlabel("Session")
    ax.set_ylabel("Mean cumulative log return (%)")
    ax.set_title(
        "Signal breakdown at 20 bp: after the break every rule only pays costs", loc="left", fontsize=11
    )
    save(
        fig,
        "fig09_signal_breakdown.png",
        "Synthetic, exploratory: 400 paths, seed 20261227, signal_vanishes environment, 20 bp. Slopes after the break = cost of trading on noise.",
    )


def fig10():
    names = [
        "weekly, full (Phase 3)",
        "forecast EWMA 5 + partial 0.5",
        "daily, full",
        "band 5 pp to boundary",
    ]
    rs = _runs("base", 5, names, n=200)
    lw_end = np.log(rs[names[0]].wealth[:, -1])
    p = int(np.argsort(lw_end)[len(lw_end) // 2])
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for i, k in enumerate(names):
        w = rs[k].wealth[p] / rs[k].wealth[p, 0]
        ax.plot(252 + np.arange(w.size), w, color=S[i], lw=1.8)
        ax.annotate(
            k, (252 + w.size - 1, w[-1]), xytext=(4, 0), textcoords="offset points", fontsize=8.5, va="center"
        )
    ax.axhline(1, color=INK2, lw=1)
    ax.set_xlim(250, 1300)
    ax.set_xlabel("Session")
    ax.set_ylabel("Wealth (start = 1)")
    ax.set_title(
        "One representative path at 5 bp (median terminal wealth of the weekly rule)", loc="left", fontsize=11
    )
    save(
        fig,
        "fig10a_representative_wealth.png",
        "Synthetic, exploratory: base market, 5 bp, path chosen as the median of 200 for the weekly rule.",
    )
    fig, ax = plt.subplots(figsize=(7.2, 4.0))
    for i, k in enumerate(names):
        g = rs[k].gross_id.mean(0)
        ax.plot(252 + np.arange(g.size), 100 * g, color=S[i], lw=1.8, label=k)
        if i != 3:
            continue
        ax.annotate(
            k,
            (252 + g.size - 1, 100 * g[-1]),
            xytext=(4, 0),
            textcoords="offset points",
            fontsize=8.5,
            va="center",
        )
    ax.axhline(70, color=INK2, lw=1, ls="--")
    ax.set_xlim(250, 1300)
    ax.set_xlabel("Session")
    ax.set_ylabel("Mean gross exposure held intraday (%)")
    ax.set_title("A failure mode: the band to boundary drifts above the 70% target", loc="left", fontsize=11)
    ax.legend(loc="lower right", fontsize=8.5)
    save(
        fig,
        "fig10b_exposure_leak.png",
        "Synthetic, exploratory: base market, 5 bp, mean over 200 paths. Dashed: 70% requested gross.",
    )


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fig1_2()
    fig3()
    fig4_6()
    fig5()
    fig7_8()
    fig9()
    fig10()


if __name__ == "__main__":
    main()
