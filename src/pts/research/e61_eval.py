"""E6-1 / E6-2 forecast evaluation (Phase 6/7 revision 5).

Revision 4 picked the "best" benchmark after the fact by total absolute error, then counted the
cards on which the forecast had the smaller absolute error than that one benchmark, and passed at
25 of 36. The review found an exact copy of consensus (BA) that passes: copying BA beats guidance
(BG) on 25 cards while its total error is larger than BG's. Two things were wrong. The metric that
chose the benchmark (total error) was not the metric that scored the forecast (a win count), and a
claim of skill "over the benchmark set" was tested against one member of it.

Revision 5 scores every comparison with one metric and tests the forecast against every eligible
benchmark at once (an intersection-union test):

* **Loss.** Card ``i`` has a declared, ex-ante scale ``s_i`` (the mean absolute four-quarter change
  of the quantity over the previous 12 quarters, in the card's own unit, with a floor). The loss of
  forecast ``x`` is ``|e_x,i| / s_i``: log points for positive quantities and percentage points for
  margins are divided by their own scale, so one card's unit never dominates the sum. The scale is
  common to every forecast on a card, so it changes how cards are weighted, never who wins a card.
* **Differential.** ``d_b,i = (|e_b,i| - |e_f,i|) / s_i`` on the cards where benchmark ``b`` exists.
  The statistic is the mean over drivers of each driver's mean differential (each economic driver
  counts once, whatever its number of cards).
* **Test.** One-sided driver-level sign-flip randomisation: under "the forecast is no better than
  ``b``" each driver's mean is symmetric about zero. Exact over all ``2**G`` flips for ``G <= 16``.
  A copy of ``b`` gives ``d = 0`` on every card, every flip ties, and ``p = 1``.
* **Pass.** Every eligible benchmark has ``p <= alpha``. Eligible: present on at least half the
  cards and on at least 8 drivers. The set holds the five single rules, their pre-declared averages,
  the mean of whatever rules exist on a card, and a guidance-else-consensus fallback, so mixing
  rules card by card is itself a member of the set.
* **Interim.** After two thirds of the planned cards (``interim_cards``: 24 of 36, 48 of 72): stop
  for futility if any eligible benchmark's statistic is at or below zero. No early pass. (Revision
  5.4: the code always used two thirds; one document said 24 cards for every journal size.)

Revision 5.4: the sign-flip test assumes each driver's mean differential is symmetric about zero
under the null. Equal expected loss does not imply that (the review's skewed counterexample passes
28% of 36-card journals), so the sign-flip test is kept only as a descriptive statistic. The
confirmatory tests, which need no symmetry, are in ``pts.research.e6_bounded``.

``old_rule_pass`` keeps the revision 4 / 4.1 rule so the counterexample stays reproducible.
Nothing here reads data or touches a journal.
"""

from __future__ import annotations

import itertools
import warnings
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

SINGLES = ("BA", "BB", "BG", "BH", "BS")
PAIR_WEIGHTS = (0.25, 0.5, 0.75)
PAIR_MEMBERS = ("BA", "BG", "BH", "BS")
MIN_COVERAGE = 0.5
MIN_DRIVERS = 8


def interim_cards(n_planned: int) -> int:
    """The single interim point for code and documents: two thirds of the planned cards."""
    return round(2 * n_planned / 3)


@dataclass(frozen=True)
class Journal:
    """One journal of ``n`` cards. Errors are forecast minus outcome in the card's native unit.

    ``bench``: (K, n) errors of the single rules, ``nan`` where a rule has no value.
    ``scale``: (n,) ex-ante positive scales. ``driver``: (n,) integer driver ids.
    """

    bench: np.ndarray
    scale: np.ndarray
    driver: np.ndarray
    names: tuple[str, ...] = SINGLES


# --------------------------------------------------------------------------- benchmark set


def benchmark_set(bench: np.ndarray, names: Sequence[str] = SINGLES) -> tuple[np.ndarray, list[str]]:
    """Revision 5 set from single-rule errors (K, ..., n) with ``nan`` for missing values.

    Returns the stacked errors (M, ..., n) and their names. Averages exist only where all their
    members exist; the mean of available rules exists wherever any rule does; the fallback takes
    guidance, else consensus, else the history baseline.
    """
    idx = {k: i for i, k in enumerate(names)}
    out, labels = [bench[i] for i in range(len(names))], list(names)
    members = [m for m in PAIR_MEMBERS if m in idx]
    for a, b in itertools.combinations(members, 2):
        for w in PAIR_WEIGHTS:
            out.append(w * bench[idx[a]] + (1 - w) * bench[idx[b]])
            labels.append(f"{w:g}{a}+{1 - w:g}{b}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-missing cards give nan, as intended
        out.append(np.nanmean(bench, axis=0))
    labels.append("mean_available")
    if {"BG", "BA", "BH"} <= idx.keys():
        fb = np.where(
            np.isnan(bench[idx["BG"]]),
            np.where(np.isnan(bench[idx["BA"]]), bench[idx["BH"]], bench[idx["BA"]]),
            bench[idx["BG"]],
        )
        out.append(fb)
        labels.append("BG_else_BA")
    return np.stack(out), labels


# --------------------------------------------------------------------------- sign-flip machinery


def _flips(g: int, max_exact: int = 16, n_random: int = 4096, seed: int = 0) -> np.ndarray:
    if g <= max_exact:
        grid = np.array(list(itertools.product((1.0, -1.0), repeat=g)))
    else:
        grid = np.random.default_rng(seed).choice((1.0, -1.0), size=(n_random, g))
        grid[0] = 1.0
    return grid


def driver_means(d: np.ndarray, avail: np.ndarray, driver: np.ndarray, n_drivers: int):
    """Per-driver means of ``d`` (..., n) over available cards; also drivers with any card."""
    onehot = (driver[:, None] == np.arange(n_drivers)[None, :]).astype(float)  # (n, G)
    a = avail.astype(float)
    s = np.einsum("...n,ng->...g", np.where(avail, d, 0.0), onehot)
    c = np.einsum("...n,ng->...g", a, onehot)
    with np.errstate(invalid="ignore", divide="ignore"):
        m = np.where(c > 0, s / np.maximum(c, 1), 0.0)
    return m, c > 0


def signflip_p(means: np.ndarray, present: np.ndarray, flips: np.ndarray) -> np.ndarray:
    """One-sided p-values for H0 "mean <= 0" from driver means (..., G); absent drivers are zeros."""
    x = np.where(present, means, 0.0)
    obs = x.sum(-1)
    flat = x.reshape(-1, x.shape[-1])
    tol = 1e-12 * (np.abs(flat).sum(-1) + 1e-300)
    out = np.empty(flat.shape[0])
    step = max(1, 2_000_000 // flips.shape[0])
    for lo in range(0, flat.shape[0], step):
        hi = min(lo + step, flat.shape[0])
        stats = flat[lo:hi] @ flips.T  # (b, F)
        out[lo:hi] = (stats >= (obs.reshape(-1)[lo:hi] - tol[lo:hi])[:, None]).mean(-1)
    return out.reshape(obs.shape)


# --------------------------------------------------------------------------- revision 5 rule


def evaluate(
    f_err: np.ndarray,
    bench: np.ndarray,
    scale: np.ndarray,
    driver: np.ndarray,
    *,
    names: Sequence[str] = SINGLES,
    alpha: float = 0.05,
    loss: str = "abs",
    with_set: bool = True,
) -> dict:
    """Revision 5 evaluation of one or many journals.

    ``f_err`` (..., n); ``bench`` (K, ..., n) single-rule errors with nan; ``scale`` (..., n) or
    (n,); ``driver`` (n,). ``loss``: "abs" (primary), "sq" (squared scaled error) or "rel"
    (bounded (Lb - Lf) / (Lb + Lf)). Returns per-benchmark statistics and the pass indicator.
    """
    if with_set:
        errs, labels = benchmark_set(bench, names)
    else:
        errs, labels = bench, list(names)
    n = f_err.shape[-1]
    g = int(driver.max()) + 1
    flips = _flips(g)
    avail = ~np.isnan(errs)  # (M, ..., n)
    lf = np.abs(f_err) / scale
    lb = np.abs(np.where(avail, errs, 0.0)) / scale
    if loss == "abs":
        d = lb - lf
    elif loss == "sq":
        d = lb**2 - lf**2
    elif loss == "rel":
        with np.errstate(invalid="ignore", divide="ignore"):
            d = np.where(lb + lf > 0, (lb - lf) / (lb + lf), 0.0)
    else:
        raise ValueError(loss)
    d = np.where(avail, d, 0.0)
    m, present = driver_means(d, avail, driver, g)
    p = signflip_p(m, present, flips)
    stat = np.where(present, m, 0.0).sum(-1) / np.maximum(present.sum(-1), 1)
    coverage = avail.sum(-1) / n
    eligible = (coverage >= MIN_COVERAGE) & (present.sum(-1) >= MIN_DRIVERS)
    passed = np.all(np.where(eligible, p <= alpha, True), axis=0) & np.any(eligible, axis=0)
    return {
        "labels": labels,
        "stat": stat,
        "p": p,
        "eligible": eligible,
        "coverage": coverage,
        "pass": passed,
    }


def interim_futile(f_err, bench, scale, driver, *, names=SINGLES, n_interim: int | None = None) -> np.ndarray:
    """Futility at the interim: any eligible benchmark with statistic <= 0 on the first cards.
    ``n_interim`` defaults to ``interim_cards`` of the journal's length (24 of 36, 48 of 72)."""
    if n_interim is None:
        n_interim = interim_cards(f_err.shape[-1])
    sl = slice(0, n_interim)
    sc = scale[..., sl] if np.ndim(scale) > 1 else scale[sl]
    r = evaluate(f_err[..., sl], bench[..., sl], sc, driver[sl], names=names, alpha=1.0)
    return np.any(r["eligible"] & (r["stat"] <= 0), axis=0)


def protocol_pass(f_err, bench, scale, driver, *, names=SINGLES, alpha=0.05, interim: bool = True):
    """Full revision 5 protocol: interim futility after two thirds of the cards (24 of 36), then the
    final test on all cards."""
    final = evaluate(f_err, bench, scale, driver, names=names, alpha=alpha)["pass"]
    if not interim:
        return final
    return final & ~interim_futile(f_err, bench, scale, driver, names=names)


def iut_pmax(f_err, bench, scale, driver, *, names=SINGLES, loss="abs") -> np.ndarray:
    """Largest p-value over eligible benchmarks: the IUT passes at level alpha iff pmax <= alpha."""
    r = evaluate(f_err, bench, scale, driver, names=names, loss=loss)
    pm = np.where(r["eligible"], r["p"], 0.0).max(0)
    return np.where(np.any(r["eligible"], axis=0), pm, 1.0)


# --------------------------------------------------------------------------- comparison rules


def old_rule_pass(f_err, bench, threshold: int = 25, *, with_combos: bool = False, names=SINGLES):
    """Revision 4 (singles) or 4.1 (with averages) rule: wins against the ex-post best benchmark by
    total absolute error in native units; ties lose; missing values count as the rule's absence
    (that rule cannot be selected unless complete)."""
    errs, _ = benchmark_set(bench, names) if with_combos else (bench, list(names))
    complete = ~np.isnan(errs).any(-1)
    tot = np.where(complete, np.abs(np.nan_to_num(errs)).sum(-1), np.inf)
    best = tot.argmin(0)
    be = np.take_along_axis(errs, best[None, ..., None], 0)[0]
    wins = (np.abs(f_err) < np.abs(be)).sum(-1)
    return wins >= threshold, wins


def win_iut_pass(f_err, bench, scale, driver, threshold: int = 25, *, names=SINGLES):
    """Alternative: win count (ties 0.5) against every eligible benchmark, each at ``threshold``
    of the cards it covers (pro-rated)."""
    errs, _ = benchmark_set(bench, names)
    avail = ~np.isnan(errs)
    n = f_err.shape[-1]
    lf, lb = np.abs(f_err), np.abs(np.where(avail, errs, 0.0))
    w = np.where(avail, (lb > lf) + 0.5 * (lb == lf), 0.0).sum(-1)
    cov = avail.sum(-1)
    g = int(driver.max()) + 1
    _, present = driver_means(np.zeros_like(lb), avail, driver, g)
    eligible = (cov / n >= MIN_COVERAGE) & (present.sum(-1) >= MIN_DRIVERS)
    need = threshold / n * cov
    return np.all(np.where(eligible, w >= need, True), axis=0)


def convex_guard_pass(f_err, bench, scale, driver, *, names=SINGLES, alpha=0.05, step=0.25):
    """Guard: also beat the in-sample best convex combination of the single rules (renormalised over
    the rules present on each card), chosen by the same scaled absolute loss."""
    k = bench.shape[0]
    grid = [
        np.array(w) / (1 / step)
        for w in itertools.product(range(int(1 / step) + 1), repeat=k)
        if sum(w) == int(1 / step)
    ]
    wts = np.stack(grid)  # (C, K)
    avail = ~np.isnan(bench)
    b0 = np.nan_to_num(bench)
    num = np.einsum("ck,k...n->c...n", wts, b0)
    den = np.einsum("ck,k...n->c...n", wts, avail.astype(float))
    with np.errstate(invalid="ignore", divide="ignore"):
        comb = np.where(den > 0, num / den, np.nan)
    tot = np.nansum(np.abs(comb) / scale, -1)
    best = tot.argmin(0)
    be = np.take_along_axis(comb, best[None, ..., None], 0)[0]
    r = evaluate(f_err, be[None], scale, driver, names=("COMBO",), alpha=alpha, with_set=False)
    return r["pass"]


# --------------------------------------------------------------------------- E6-2


def e62_numeric_pass(f_err, bench, driver, *, names=SINGLES, margin=None, scale=None, alpha=0.05):
    """E6-2 for numeric calls (revision 5). A call is "differing" when the forecast differs from
    consensus (BA) by more than ``margin * scale`` (decided at sealing, not from the outcome). On
    those cards the call is the side of BA the forecast lies on; every benchmark has a side too
    (its value against BA). The forecast must have more correct sides than each benchmark on the
    same cards, by an exact one-sided sign test on discordant pairs (McNemar) at ``alpha``, for every
    benchmark present on at least half of the differing cards. Benchmarks equal to BA on a card make
    no call there and count as wrong (they do not differ)."""
    from scipy.stats import binom

    idx = {k: i for i, k in enumerate(names)}
    ba = bench[idx["BA"]]
    fc_minus_ba = f_err - ba  # forecast minus consensus (outcome cancels)
    y_minus_ba = -ba  # outcome minus consensus
    thr = 0.0 if margin is None else margin * scale
    differ = (~np.isnan(ba)) & (np.abs(fc_minus_ba) > thr)
    f_right = np.sign(fc_minus_ba) == np.sign(y_minus_ba)
    ok = np.ones(f_err.shape[:-1], bool)
    any_tested = np.zeros(f_err.shape[:-1], bool)
    for k, name in enumerate(names):
        if name == "BA":
            continue
        bk = bench[k] - ba
        avail = differ & ~np.isnan(bk)
        b_right = (np.sign(np.nan_to_num(bk)) == np.sign(y_minus_ba)) & (np.nan_to_num(bk) != 0)
        win = (avail & f_right & ~b_right).sum(-1)
        lose = (avail & ~f_right & b_right).sum(-1)
        disc = win + lose
        p = np.where(disc > 0, binom.sf(win - 1, np.maximum(disc, 1), 0.5), 1.0)
        tested = avail.sum(-1) >= 0.5 * np.maximum(differ.sum(-1), 1)
        ok &= np.where(tested, p <= alpha, True)
        any_tested |= tested
    n_diff = differ.sum(-1)
    g_diff = np.zeros_like(n_diff)
    for g in range(int(driver.max()) + 1):
        g_diff = g_diff + (differ & (driver == g)).any(-1)
    enough = (n_diff >= 20) & (g_diff >= 7)
    return ok & any_tested & enough, n_diff


def e62_old_pass(f_err, bench, driver, *, names=SINGLES, cap: int = 3, n_score: int = 20, need: int = 16):
    """Revision 4 E6-2: share of differing calls whose side of consensus is right, against 50%, on
    the first ``n_score`` differing calls with at most ``cap`` per driver; pass at ``need``."""
    ba = bench[names.index("BA")]
    side_f = np.sign(f_err - ba)
    side_y = np.sign(-ba)
    differ = (~np.isnan(ba)) & (side_f != 0)
    right = side_f == side_y
    out = np.zeros(f_err.shape[:-1], bool)
    flat_d, flat_r = differ.reshape(-1, differ.shape[-1]), right.reshape(-1, right.shape[-1])
    res = np.zeros(flat_d.shape[0], bool)
    for r in range(flat_d.shape[0]):
        used, cnt, hits = {}, 0, 0
        for i in np.nonzero(flat_d[r])[0]:
            g = int(driver[i])
            if used.get(g, 0) >= cap:
                continue
            used[g] = used.get(g, 0) + 1
            cnt += 1
            hits += int(flat_r[r, i])
            if cnt == n_score:
                break
        res[r] = cnt >= n_score and hits >= need and len(used) >= 7
    out = res.reshape(out.shape)
    return out
