"""Phase 4 Experiment 3: numerical checks of the hand examples in docs/phase4/exp3/MATH_FOUNDATIONS.md.

Every number quoted in that document is printed here (exact enumeration where possible, small
Monte Carlo otherwise, seeds fixed). Run: uv run python scripts/p4e3_math_checks.py
"""

from __future__ import annotations

import itertools
import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import norm

OUT = Path("docs/phase4/exp3/results/math_checks.json")
res: dict = {}


def show(k, v):
    res[k] = v
    print(f"{k}: {v}")


# E1 Shannon's demon (doubling / halving, p = 1/2, cash 0): exact enumeration over 10 periods
n = 10
bh, cm = [], []
for path in itertools.product([2.0, 0.5], repeat=n):
    w_bh = np.prod(path)
    w_cm = np.prod([0.5 + 0.5 * x for x in path])
    bh.append(w_bh)
    cm.append(w_cm)
bh, cm = np.array(bh), np.array(cm)
show("E1_mean_BH", float(bh.mean()))  # 1.25^10
show("E1_mean_CM50", float(cm.mean()))  # 1.125^10
show("E1_median_BH", float(np.median(bh)))
show("E1_median_CM50", float(np.median(cm)))
show("E1_P_CM_beats_BH", float(np.mean(cm > bh)))
show("E1_growth_per_period_CM50", math.log(1.5 * 0.75) / 2)

# E2 continuous-time constant mix: g(w) = r + w mu - w^2 s^2 / 2 (mu = excess arithmetic drift)
s, r = 0.18, 0.02


def g(w, mu):
    return r + w * mu - 0.5 * w * w * s * s


mu_zero_log = s * s / 2 - r  # zero log drift of the price
mu_price_mart = -r  # martingale in price
show("E2_mu_zero_log_drift", mu_zero_log)
show("E2_g_cash", g(0, mu_zero_log))
show("E2_g_w50_zero_log", g(0.5, mu_zero_log))
show("E2_g_w100_zero_log", g(1.0, mu_zero_log))
show("E2_best_w_zero_log", max(0.0, mu_zero_log / s**2))
show("E2_sigma_needed_to_beat_cash_at_zero_log_drift", math.sqrt(2 * r))
show("E2_g_w100_price_martingale", g(1.0, mu_price_mart))
show("E2_g_w50_price_martingale", g(0.5, mu_price_mart))
for sig in (0.30, 0.60, 0.80):
    mu = sig * sig / 2 - r
    best = mu / sig**2
    show(f"E2_demon_gain_vs_cash_sigma{int(sig * 100)}", (best * mu - 0.5 * best**2 * sig**2, best))

# E3 discounted martingale: every predictable rule has E[discounted W_T] = W_0 - E[costs]
rng = np.random.default_rng(3)
P, T = 200_000, 50
x = rng.choice([math.log(1.1), math.log(1 / 1.1)], size=(P, T))
up = 1.1 - 1
dn = 1 / 1.1 - 1
p_up = -dn / (up - dn)  # makes the simple return mean zero (rf = 0)
x = np.where(rng.random((P, T)) < p_up, up, dn)
Wg = np.ones(P)
Wd = np.ones(P)
price = np.ones(P)
for t in range(T):
    wgt = np.clip(1.0 - (price - 1.0), 0, 1)  # buy dips, sell rallies (deviation rule)
    Wg *= 1 + wgt * x[:, t]
    wgt2 = np.where(price < 1, 1.0, 0.0)  # dip buyer: all in below the start, cash above
    Wd *= 1 + wgt2 * x[:, t]
    price *= 1 + x[:, t]
show("E3_martingale_mean_W_deviation_rule", (float(Wg.mean()), float(Wg.std() / math.sqrt(P))))
show("E3_martingale_mean_W_dip_rule", (float(Wd.mean()), float(Wd.std() / math.sqrt(P))))
show("E3_martingale_P_dip_rule_gain", float(np.mean(Wd > 1)))
show("E3_martingale_median_dip_rule", float(np.median(Wd)))


# E4 grid as a short straddle: fixed grid, unit 1 share per level of 10 around 100, 2 levels each side
def grid_path(path):
    """Fixed arithmetic grid, one share per level, prices on the levels 80..120; holds 2 at 100."""
    held = 2
    cash = 0.0
    real = 0.0
    lots = [100.0, 100.0]
    for p in path[1:]:
        want = {80: 4, 90: 3, 100: 2, 110: 1, 120: 0}[p]
        while held < want:
            cash -= p
            lots.append(p)
            held += 1
        while held > want:
            cash += p
            b = lots.pop()
            real += p - b
            held -= 1
    return cash + held * path[-1] - 200.0, real, held


for name, path in {
    "oscillate_back_to_100": [100, 90, 100, 90, 100, 110, 100],
    "end_at_80": [100, 90, 100, 90, 80],
    "end_at_120": [100, 110, 100, 110, 120],
    "straight_down_to_80": [100, 90, 80],
}.items():
    keys = ("wealth_change", "realized_lifo", "units")
    show(f"E4_grid_{name}", dict(zip(keys, grid_path(path), strict=True)))

# E5 fixed-grid exit probability (driftless log BM): P(min over T < -a) = 2 Phi(-a / (s sqrt T))
for a_pct, T_ in ((25, 10), (25, 1), (50, 10)):
    a = -math.log(1 - a_pct / 100)
    show(f"E5_P_below_minus{a_pct}pct_within_{T_}y", 2 * norm.cdf(-a / (s * math.sqrt(T_))))

# E6 grid spacing with costs, round-trip count ~ s^2 T / d^2 (log BM, spacing d in log)
c = 0.0005
d_opt = 4 * c
show("E6_spacing_maximising_gross_minus_cost_harvest", d_opt)
show("E6_round_trips_per_year_at_d", {d: s * s / d / d for d in (0.002, 0.01, 0.05)})
show("E6_break_even_spacing_one_way_cost", 2 * c)

# E7 mean reversion timing gain: w = w0 - kappa z, gain per session = kappa (1 - phi) sigma_X
for hl, xvol in ((20, 0.15), (60, 0.15), (250, 0.15), (60, 0.05)):
    phi = 0.5 ** (1 / hl)
    sx = xvol / math.sqrt(252)
    sX = sx / math.sqrt(1 - phi * phi)
    gain = 0.2 * (1 - phi) * sX * 252
    show(f"E7_gain_per_year_kappa0.2_hl{hl}_xvol{int(xvol * 100)}", {"sigma_X": sX, "gain": gain})

# E8 structural break: expected gain per year of a dip/grid book with harvest h per year and
# inventory exposure I (fraction of wealth) under breaks at rate lam per year of severity L
for h, I_, lam, L in ((0.02, 0.3, 0.05, 0.5), (0.02, 0.3, 0.1, 0.7), (0.01, 0.5, 0.05, 0.5)):
    show(f"E8_net_h{h}_I{I_}_lam{lam}_L{L}", h - lam * I_ * L)
show("E8_years_of_harvest_lost_to_one_break_h2pct_I30_L50", 0.3 * 0.5 / 0.02)

# E9 Ernie Chan averaging-in example ($4 budget, price 2, reverts to 3; p = P(dip to 1)):
# A averaging-in (1 at 2, 2 more at 1) = 1 + 4p; B all-in at 2 = 2; C all on the dip (4 at 1) = 8p
for p_ in (0.1, 0.25, 0.5):
    show(f"E9_chan_p{p_}", {"averaging_in": 1 + 4 * p_, "all_in_now": 2.0, "all_on_dip": 8 * p_})

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(res, indent=1, default=float))
print("wrote", OUT)
