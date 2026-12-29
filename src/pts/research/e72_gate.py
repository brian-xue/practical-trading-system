"""Simulation of the E7-2 earnings-move forecast gate (Phase 6/7 revision 4).

Synthetic stress tests of *skill attribution*, not estimates of live probabilities. Every
parameter (true-to-implied ratio, season and name effects, event information, tail weight) is an
assumption chosen to probe the decision rule.

Data-generating model, per replication, season ``g`` and name ``j``::

    log s_mkt[g, j] = log 0.06 + n_j + e_gj            (the option-implied event SD)
    log sigma[g, j] = log s_mkt + log c0 + a_g + b_j + u_gj
    x[g, j]         = sigma * eps,  eps ~ Student-t(nu) scaled to unit variance

``c0`` is the average true-to-implied ratio (below 1 = a volatility risk premium in implied
moves), ``a_g`` a season effect (AR(1) across seasons: a persistent calibration error), ``b_j`` a
persistent name effect, ``u`` event-specific information that the implied move does not contain.
``h`` is the root-mean-square of a name's eight previous moves (a historical realised-move
baseline), which sees ``c0`` and ``b_j`` but not ``a_g`` or ``u``. Revision 4.1 also builds the
RMS of the last 20, 40 and 80 moves (``hist_set``), because a longer public history estimates a
persistent name effect better and must be in the benchmark set (see ``simulate``).

Forecasts are scored with the same fixed shape as doc 12: Student-t, 4 degrees of freedom,
centred at zero, scaled to the stated SD (scale = SD / sqrt 2). Only the log SD differs between
forecasts.

Three questions are separated (revision 4):

1. ``raw``: does the forecast beat the raw implied move? (The revision 3 primary gate.)
2. ``level``: does it beat calibrated level benchmarks (fixed and rolling haircuts)? Descriptive.
3. ``skill``: does it carry company- or event-specific information? Each season, the forecast and
   every benchmark are rescaled by their own in-season best common factor (maximum likelihood on
   that season's events), which removes anything a common haircut, rolling calibration or
   season-wide volatility level can explain. The benchmark is the best, chosen after the fact over
   all scored seasons, of a pre-declared set: implied-move / historical-move blends at weights
   0, 0.25, 0.5, 0.75, 1 and name-level rolling haircuts shrunk with k = 1, 4, 16. Pass if the
   mean of the per-season score differences is positive, one-sided t-test across seasons, p < 0.05.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.stats import t as tdist

LOG_S0 = math.log(0.06)
BLEND_WEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)
NAME_SHRINK = (1.0, 4.0, 16.0)


@dataclass(frozen=True)
class World:
    c0: float = 1.0  # true event SD / implied event SD, on average
    sd_a: float = 0.0  # season effect on log ratio (stationary SD)
    phi: float = 0.0  # AR(1) persistence of the season effect across seasons
    sd_b: float = 0.0  # persistent name effect on log ratio
    tau: float = 0.0  # event-specific log-SD information absent from the implied move
    nu: float = 4.0  # tail of the true move distribution (Student-t df; inf = normal)
    sd_name_s: float = 0.35  # cross-name spread of log implied SD
    sd_event_s: float = 0.15  # event-to-event spread of a name's log implied SD


@dataclass(frozen=True)
class Forecaster:
    """How 'our' forecast is formed. Mechanical kinds use no event-specific information.

    kind: raw | fixed | rolling | name_rolling | blend | oracle_season | oracle_name | informative
    """

    kind: str = "raw"
    c: float = 1.0  # fixed haircut
    k: float = 1.0  # name_rolling shrinkage
    w: float = 0.5  # blend weight on log implied
    q: float = 0.0  # informative: share of var(u) in our signal (0 = none, 1 = knows u)
    hist_n: int = 8  # blend: number of earlier moves in the historical RMS


def t4_logscore(x2: np.ndarray, log_sd: np.ndarray) -> np.ndarray:
    """Log density (up to a constant) of a Student-t(4) scaled to SD exp(log_sd), at x^2 = x2."""
    return -log_sd - 2.5 * np.log1p(x2 / (2.0 * np.exp(2.0 * log_sd)))


def season_rescale(x2: np.ndarray, log_sd: np.ndarray, iters: int = 30) -> np.ndarray:
    """Add to ``log_sd`` the in-season maximum-likelihood common shift (last axis = events).

    For the t(4) score, d l / d eta = -1 + 5w/(1+w), d2 l / d eta2 = -10w/(1+w)^2 with
    w = x^2 / (2 sd^2); the sum over events is concave in the shift, so Newton converges.
    """
    k = 0.5 * np.log(np.maximum((x2 / np.exp(2.0 * log_sd)).mean(-1, keepdims=True), 1e-300))
    for _ in range(iters):
        w = x2 / (2.0 * np.exp(2.0 * (log_sd + k)))
        g = (-1.0 + 5.0 * w / (1.0 + w)).sum(-1, keepdims=True)
        h = (-10.0 * w / (1.0 + w) ** 2).sum(-1, keepdims=True)
        step = g / np.minimum(h, -1e-12)
        k = k - np.clip(step, -2.0, 2.0)
    return log_sd + k


def common_mle(x2: np.ndarray, log_sd: np.ndarray, iters: int = 30) -> np.ndarray:
    """One in-sample common shift over all seasons and events (axes -2, -1)."""
    r = x2.reshape(x2.shape[0], -1)
    ls = log_sd.reshape(r.shape)
    return season_rescale(r, ls, iters).reshape(log_sd.shape)


def _unit_eps(rng, shape, nu):
    if not np.isfinite(nu):
        return rng.standard_normal(shape)
    return rng.standard_t(nu, shape) / math.sqrt(nu / (nu - 2.0))


def _ttest_pass(d: np.ndarray, alpha: float = 0.05) -> np.ndarray:
    """One-sided t-test across the last axis (seasons). Zero spread never passes."""
    g = d.shape[-1]
    m = d.mean(-1)
    s = d.std(-1, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        tt = np.where(s > 1e-12, m / (s / math.sqrt(g)), -np.inf)
    return tt > tdist.ppf(1 - alpha, g - 1)


def simulate(
    world: World,
    fc: Forecaster,
    reps: int = 20_000,
    scored: int = 12,
    burn: int = 2,
    names: int = 27,
    seed: int = 20261229,
    batch: int = 1_000,
    futility_at: int = 8,
    hist_set: tuple = (8,),
) -> dict:
    """Pass frequencies of the revision 3 rule and the revision 4 gates for one scenario.

    ``hist_set`` lists the history lengths (number of earlier moves) whose implied/historical
    blends enter the pre-declared skill benchmark set. ``(8,)`` is revision 4 exactly (same random
    stream); revision 4.1 uses ``(8, 20, 40, 80)``.
    """
    n_max = max(max(hist_set), fc.hist_n)
    rng = np.random.default_rng(seed)
    G = burn + scored
    tot = dict.fromkeys(
        (
            "rev3_raw",
            "rev3_raw_plus_8q",
            "rev3_full",
            "rev4_level_vs_best_calibrated",
            "rev4_skill",
            "rev4_skill_after_futility",
            "rev4_futility_stop",
        ),
        0,
    )
    mean_d = []
    done = 0
    while done < reps:
        b_ = min(batch, reps - done)
        done += b_
        n_j = rng.normal(0, world.sd_name_s, (b_, 1, names))
        log_s = LOG_S0 + n_j + rng.normal(0, world.sd_event_s, (b_, G, names))
        # AR(1) season effect, stationary
        a = np.empty((b_, G, 1))
        a[:, 0, 0] = rng.normal(0, world.sd_a, b_)
        innov = world.sd_a * math.sqrt(max(1.0 - world.phi**2, 0.0))
        for g in range(1, G):
            a[:, g, 0] = world.phi * a[:, g - 1, 0] + rng.normal(0, 1, b_) * innov
        b = rng.normal(0, world.sd_b, (b_, 1, names))
        u = rng.normal(0, world.tau, (b_, G, names)) if world.tau > 0 else np.zeros((b_, G, names))
        log_sig = log_s + math.log(world.c0) + a + b + u
        x2 = (np.exp(log_sig) * _unit_eps(rng, (b_, G, names), world.nu)) ** 2
        # historical realised-move baseline: RMS of 8 earlier moves (sees c0 and b_j only)
        # (revision 4.1: also RMS of the last 20, 40 and 80 moves; nested in one draw of n_max moves)
        eps2_hist = _unit_eps(rng, (b_, G, names, n_max), world.nu) ** 2
        h_noise = rng.normal(0, 0.1, (b_, G, names))
        base_h = log_s + math.log(world.c0) + b + h_noise
        log_hn = {
            n: base_h + 0.5 * np.log(eps2_hist[..., :n].mean(-1)) for n in set(hist_set) | {8, fc.hist_n}
        }
        del eps2_hist

        # rolling quantities from earlier seasons only
        ratio2 = x2 / np.exp(2 * log_s)
        cum_all = np.cumsum(ratio2.mean(-1), 1)  # (b, G)
        roll_common = np.zeros((b_, G, 1))
        roll_common[:, 1:, 0] = 0.5 * np.log(cum_all[:, :-1] / np.arange(1, G))
        last_season = np.zeros((b_, G, 1))
        last_season[:, 1:, 0] = 0.5 * np.log(ratio2.mean(-1)[:, :-1])
        cum_name = np.cumsum(ratio2, 1)
        name_log = np.zeros((b_, G, names))
        name_log[:, 1:, :] = 0.5 * np.log(cum_name[:, :-1, :] / np.arange(1, G)[None, :, None])
        n_prev = np.arange(G)[None, :, None].astype(float)

        def name_roll(k, log_s=log_s, rc=roll_common, n_prev=n_prev, name_log=name_log):
            return log_s + rc + n_prev / (n_prev + k) * (name_log - rc)

        # our forecast (log SD)
        kd = fc.kind
        if kd == "raw":
            ours = log_s.copy()
        elif kd == "fixed":
            ours = log_s + math.log(fc.c)
        elif kd == "rolling":
            ours = log_s + roll_common
        elif kd == "name_rolling":
            ours = name_roll(fc.k)
        elif kd == "blend":
            ours = fc.w * log_s + (1 - fc.w) * log_hn[fc.hist_n] + math.log(fc.c)
        elif kd == "oracle_season":
            ours = log_s + math.log(world.c0) + a
        elif kd == "oracle_name":
            ours = log_s + math.log(world.c0) + b
        elif kd == "informative":
            if world.tau > 0 and fc.q > 0:
                sd_e = world.tau * math.sqrt((1 - fc.q) / fc.q) if fc.q < 1 else 0.0
                sig = u + rng.normal(0, 1, u.shape) * sd_e
                ours = log_s + roll_common + fc.q * sig
            else:
                ours = log_s + roll_common
        else:
            raise ValueError(kd)

        S = slice(burn, G)
        x2s, ours_s, log_s_s = x2[:, S], ours[:, S], log_s[:, S]
        sc = t4_logscore

        # ---- revision 3 rule (raw comparison, 8-season futility, premium check) on scored seasons
        d_raw = (sc(x2s, ours_s) - sc(x2s, log_s_s)).mean(-1)
        p_raw = _ttest_pass(d_raw)
        p8 = p_raw & (d_raw[:, :futility_at].mean(-1) > 0)
        r2s = ratio2[:, S].mean(-1)
        adj = np.zeros((b_, scored, 1))
        adj[:, 2:, 0] = 0.5 * np.log(np.cumsum(r2s, 1)[:, 1:-1] / np.arange(2, scored))
        d_prem = (sc(x2s, ours_s) - sc(x2s, log_s_s + adj)).mean(-1)
        p3 = p8 & (d_prem.mean(-1) > 0)

        # ---- revision 4 level comparison (descriptive): best calibrated level benchmark, ex post
        lev = [
            log_s_s,
            log_s_s + roll_common[:, S],
            log_s_s + last_season[:, S],
            common_mle(x2s, log_s_s),
        ]
        lev_scores = np.stack([sc(x2s, c).mean(-1) for c in lev])  # (L, b, scored)
        best_lev = lev_scores.sum(-1).argmax(0)
        d_lev = sc(x2s, ours_s).mean(-1) - lev_scores[best_lev, np.arange(b_)]
        p_lev = _ttest_pass(d_lev)

        # ---- revision 4 skill gate: in-season rescaling removes every common factor
        cands = [log_s_s] + [
            w * log_s_s + (1 - w) * log_hn[n][:, S] for n in hist_set for w in BLEND_WEIGHTS if w < 1.0
        ]
        cands += [name_roll(k)[:, S] for k in NAME_SHRINK]
        cs = np.stack([sc(x2s, season_rescale(x2s, c)).mean(-1) for c in cands])  # (C, b, scored)
        ours_cs = sc(x2s, season_rescale(x2s, ours_s)).mean(-1)
        best = cs.sum(-1).argmax(0)
        d_sk = ours_cs - cs[best, np.arange(b_)]
        p_sk = _ttest_pass(d_sk)
        best8 = cs[:, :, :futility_at].sum(-1).argmax(0)
        d8 = ours_cs[:, :futility_at] - cs[best8, np.arange(b_), :futility_at]
        fut = d8.mean(-1) <= 1e-12
        tot["rev3_raw"] += int(p_raw.sum())
        tot["rev3_raw_plus_8q"] += int(p8.sum())
        tot["rev3_full"] += int(p3.sum())
        tot["rev4_level_vs_best_calibrated"] += int(p_lev.sum())
        tot["rev4_skill"] += int(p_sk.sum())
        tot["rev4_skill_after_futility"] += int((p_sk & ~fut).sum())
        tot["rev4_futility_stop"] += int(fut.sum())
        mean_d.append(d_sk.mean(-1))
    out = {k: v / reps for k, v in tot.items()}
    md = np.concatenate(mean_d)
    out["rev4_skill_mean_season_diff"] = float(md.mean())
    out["reps"] = reps
    out["scored_seasons"] = scored
    return out
