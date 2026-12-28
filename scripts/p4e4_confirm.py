"""Phase 4 Experiment 4 confirmation: runs exactly the hypotheses frozen in
docs/phase4/exp4/protocol.json (which records the SHA-256 of PROTOCOL.md) and writes
docs/phase4/exp4/results_v2/confirm.json (the corrected engine; the original v1 results stay
in docs/phase4/exp4/results/ for audit; set P4E4_RESULTS to write elsewhere). Run from the
repository root:

    uv run python scripts/p4e4_confirm.py            # all hypotheses
    uv run python scripts/p4e4_confirm.py H1a H3b    # selected ones
    uv run python scripts/p4e4_confirm.py --merge    # rebuild confirm.json from the parts

The script refuses to run if PROTOCOL.md does not match the recorded hash.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

from pts.portfolio.position import cashflow as CF
from pts.portfolio.position import env4 as E4
from pts.portfolio.position import exp4 as X
from pts.portfolio.position import policies4 as PL

DOC = Path("docs/phase4/exp4")
OUT = Path(os.environ.get("P4E4_RESULTS", DOC / "results_v2")) / "confirm.json"


def load_protocol() -> dict:
    proto = json.loads((DOC / "protocol.json").read_text())
    h = hashlib.sha256((DOC / "PROTOCOL.md").read_bytes()).hexdigest()
    if h != proto["protocol_md_sha256"]:
        sys.exit(f"PROTOCOL.md hash {h} does not match protocol.json; refusing to run")
    return proto


def policy(name: str, target=None):
    """Named policy constructors used by protocol.json."""
    t = target
    F = PL.FixedMix
    table = {
        "immediate": lambda: PL.Immediate(target=t),
        "sched12": lambda: PL.Schedule(12),
        "sched3": lambda: PL.Schedule(3),
        "dip10_start": lambda: PL.WaitDip(0.10, "start", None),
        "dip10_start_mw12": lambda: PL.WaitDip(0.10, "start", 12),
        "tactical10": lambda: PL.Tactical(0.10, target=t),
        "tactical30": lambda: PL.Tactical(0.30, target=t),
        "gate_signal": lambda: PL.Gate("signal", 12),
        "gate_value_signal": lambda: PL.Gate("signal", 12, smooth=1),
        "contrib_waterfill": lambda: F(1.0, t, "contrib", "waterfill"),
        "contrib_first_band5": lambda: F(1.0, t, "contrib_first", "waterfill", band=0.05),
        "contrib_most_under": lambda: F(1.0, t, "contrib", "most_under"),
        "monthly": lambda: F(1.0, t, "monthly", "prop"),
    }
    return table[name]


def flows(spec: dict, target=None):
    k = spec["kind"]
    if k == "lump":
        return X.flows_lump(spec["amount"])
    if k == "monthly":
        return X.flows_monthly(spec["amount"], initial=spec.get("initial", 0.0))
    if k == "holdings":
        return X.flows_holdings(spec["holdings"], spec["amount"], weights=target)
    if k == "income":
        return X.flows_income(E4.IncomeSpec(**spec["income"]))
    raise ValueError(k)


def execution(spec: dict | None) -> CF.CFExec:
    return CF.CFExec(**(spec or {}))


def run_hypothesis(h: dict, proto: dict) -> dict:
    env, years = h["env"], h["years"]
    tg = X.target_of(env, years) if env in X.MULTI_ENVS else None
    fl = flows(h["flows"], tg)
    ex = execution(h.get("exec"))
    sig = h.get("signal")
    floor = h.get("floor", 0.0)
    fx, fb = policy(h["x"], tg), policy(h["b"], tg)
    pols = {"x": fx}
    if h["benchmark"] == "base":
        pols["b"] = fb
    else:  # EMG of x: the base policy is still run for the exposure part
        pols["base"] = fb
    res = X.run_cell(env, years, fl, pols, h["seed"], h["paths"], ex, sig)
    out = {"x": X.summary(res["x"], floor)}
    if h["benchmark"] == "base":
        p = X.paired(res["x"], res["b"], floor=floor)
        out["b"] = X.summary(res["b"], floor)
    else:
        w, parts = X.calibrate(env, years, fl, fx, h["seed"], proto["paths_cal"], ex, sig)
        gp = {"emg": lambda: PL.Glide(w, target=tg)}
        for b, wb in enumerate(parts):
            gp[f"emg_b{b}"] = lambda wb=wb: PL.Glide(wb, target=tg)
        rr = X.run_cell(env, years, fl, gp, h["seed"], h["paths"], ex, sig)
        cal = [rr[f"emg_b{b}"] for b in range(len(parts))]
        p = X.paired(res["x"], rr["emg"], cal, floor=floor)
        out["b"] = X.summary(rr["emg"], floor)
        out["base"] = X.summary(res["base"], floor)
        out["exposure_emg_vs_base"] = X.paired(rr["emg"], res["base"], floor=floor)
        out["x_vs_base"] = X.paired(res["x"], res["base"], floor=floor)
        out["emg_mean_exposure_path"] = w[::3].tolist()
    z, d = proto["z"], proto["margin"]
    v, lo, hi = X.verdict(p["d_log"], p["se"], d, z)
    out["paired"] = p
    out["verdict"] = {"verdict": v, "lo": lo, "hi": hi, "z": z, "margin": d, "prediction": h["prediction"]}
    return out


def main(argv: list[str]) -> None:
    """Each hypothesis is written to results_v2/confirm_parts/<id>.json as soon as it finishes, so
    several processes can run disjoint hypotheses; confirm.json is then rebuilt from all parts."""
    proto = load_protocol()
    hyps = proto["hypotheses"]
    want = set(argv) - {"--merge"} or {h["id"] for h in hyps}
    parts = OUT.parent / "confirm_parts"
    parts.mkdir(parents=True, exist_ok=True)
    if "--merge" not in argv:
        for h in hyps:
            if h["id"] not in want:
                continue
            t = time.time()
            r = run_hypothesis(h, proto)
            v = r["verdict"]
            print(
                f"{h['id']}: d_log {100 * r['paired']['d_log']:+.3f} "
                f"[{100 * v['lo']:+.3f}, {100 * v['hi']:+.3f}] {v['verdict']} "
                f"(prediction {h['prediction']}) {time.time() - t:.0f}s",
                flush=True,
            )
            (parts / f"{h['id']}.json").write_text(json.dumps(_r(r), indent=1))
    res = {"protocol_version": proto["version"], "protocol_md_sha256": proto["protocol_md_sha256"]}
    for h in hyps:
        f = parts / f"{h['id']}.json"
        if f.exists():
            res[h["id"]] = json.loads(f.read_text())
    OUT.write_text(json.dumps(res, indent=1))


def _r(x):
    import numpy as np

    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else round(float(x), 7)
    if isinstance(x, np.integer):
        return int(x)
    return x


if __name__ == "__main__":
    main(sys.argv[1:])
