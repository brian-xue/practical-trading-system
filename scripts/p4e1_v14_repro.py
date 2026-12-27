"""Reproduce the v1.4 minimum-fee case: sales at flat prices and unchanged targets.

Run on the current code, or with PYTHONPATH pointing at an older checkout's src/ to see v1.3:

    uv run --frozen python scripts/p4e1_v14_repro.py
"""

import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "tests"))
import numpy as np
from test_position_bugfix import both
from test_position_sim import FixedTarget, synth

from pts.portfolio.position import managers as M
from pts.portfolio.position import sim

S0 = 5


def cfg():
    return sim.SimConfig(
        k_real_bps=5, warmup=S0, hard_cap=0.6, reset_to=0.5, max_gross=0.9, capital=10_000.0, fee_min=1.0
    )


T = 60
C = np.full((T, 2), 100.0)
for every in (1, 5):
    r = both(
        synth(C.copy(), C.copy()),
        M.Policy("p", M.Immediate(), decide_every=every),
        FixedTarget([0.45, 0.45]),
        cfg(),
    )
    print("flat every", every, "sells", r.counts["sell_orders"][0])
C2 = np.full((40, 2), 100.0)
C2[12:] = 110.0
r = both(synth(C2.copy(), C2.copy()), M.Policy("p", M.Immediate()), FixedTarget([0.45, 0.45]), cfg())
print("jump daily sells", r.counts["sell_orders"][0])
rng = np.random.default_rng(1)
_ = rng.normal(0, 0.01, (T, 2))  # same draws as repro_minfee second label
C3 = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (T, 2)), axis=0))
r = both(synth(C3.copy(), C3.copy()), M.Policy("p", M.Immediate()), FixedTarget([0.45, 0.45]), cfg())
print("rw daily sells", r.counts["sell_orders"][0])
