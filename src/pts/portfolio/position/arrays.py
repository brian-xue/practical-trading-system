"""Market paths from the Phase 3 generator, stacked over paths.

``build(spec, seed, paths)`` calls :func:`pts.portfolio.harness.dgp.generate` for each path
and stacks what the closed loop needs into arrays of shape (P, T, m). Nothing here changes the
generator; the arrays are a cache of its output (deterministic in ``(spec, seed, path)``).

Observable: ``open``, ``close``, ``forecast`` (f_t, known at the close of t, about the
open-to-close return of t+1), ``rf`` (daily simple cash rate, applied every session).
Hidden (oracle diagnostics and attribution only): ``latent`` (s_t), ``pred`` (expected
predictive part of the open-to-close return), ``base`` (expected premium + alpha part of the
open-to-close return, excess of cash), ``gap_exp`` (expected overnight return), ``stress``
(stress level L_t in [0, 1], used only to scale realised costs in stress environments).
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from pts.portfolio.harness.dgp import MarketSpec, generate


@dataclass
class MarketArrays:
    open: np.ndarray  # (P, T, m)
    close: np.ndarray  # (P, T, m)
    forecast: np.ndarray  # (P, T, m)
    rf: np.ndarray  # (T,)
    latent: np.ndarray  # (P, T, m)
    pred: np.ndarray  # (P, T, m)
    base: np.ndarray  # (P, T, m)
    gap_exp: np.ndarray  # (P, T, m)
    stress: np.ndarray  # (P, T)
    seed: int
    paths: tuple[int, ...]

    @property
    def shape(self) -> tuple[int, int, int]:
        return self.close.shape

    def subset(self, idx) -> MarketArrays:
        idx = np.asarray(idx)
        return MarketArrays(
            open=self.open[idx],
            close=self.close[idx],
            forecast=self.forecast[idx],
            rf=self.rf,
            latent=self.latent[idx],
            pred=self.pred[idx],
            base=self.base[idx],
            gap_exp=self.gap_exp[idx],
            stress=self.stress[idx],
            seed=self.seed,
            paths=tuple(int(self.paths[i]) for i in idx),
        )


_FIELDS = ("open", "close", "forecast", "latent", "pred", "base", "gap_exp", "stress")


def spec_key(spec: MarketSpec, seed: int, paths: tuple[int, ...]) -> str:
    blob = json.dumps({"spec": asdict(spec), "seed": seed, "paths": list(paths)}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:20]


def cache_dir() -> Path:
    d = Path(os.environ.get("PTS_P4_CACHE", Path.home() / ".cache" / "pts_p4"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def build(spec: MarketSpec, seed: int, paths, *, cache: bool = True) -> MarketArrays:
    """Stack ``generate(spec, seed, p)`` for p in ``paths`` (cached on local disk, never in git)."""
    paths = tuple(int(p) for p in paths)
    f = cache_dir() / f"{spec_key(spec, seed, paths)}.npz" if cache else None
    if f is not None and f.exists():
        z = np.load(f)
        return MarketArrays(**{k: z[k] for k in _FIELDS}, rf=z["rf"], seed=seed, paths=paths)
    P, T, m = len(paths), spec.n_days, spec.n_assets
    out = {k: np.zeros((P, T, m)) for k in _FIELDS if k != "stress"}
    out["stress"] = np.zeros((P, T))
    rf = None
    for i, p in enumerate(paths):
        w = generate(spec, seed, p)
        o, tr = w.observable, w.truth
        out["open"][i] = o.open.to_numpy()
        out["close"][i] = o.close.to_numpy()
        if o.forecast is not None:
            out["forecast"][i] = o.forecast.to_numpy()
        if tr.latent is not None:
            out["latent"][i] = tr.latent.to_numpy()
        comp = tr.components
        out["pred"][i] = comp["predictive"].to_numpy()
        out["base"][i] = comp["premium"].to_numpy() + comp["alpha"].to_numpy()
        out["gap_exp"][i] = comp["gap"].to_numpy()
        if tr.stress_level is not None:
            out["stress"][i] = tr.stress_level.to_numpy()
        rf = o.cash_rate.to_numpy()
    arr = MarketArrays(**out, rf=rf, seed=seed, paths=paths)
    if f is not None:
        np.savez(f, rf=rf, **{k: getattr(arr, k) for k in _FIELDS})
    return arr
