"""Main comparison of sizing rules on shared synthetic paths.

    python scripts/ps_grid.py dev                     development environments and seeds
    python scripts/ps_grid.py eval                    the frozen evaluation grid
    python scripts/ps_grid.py eval --env mixed        one environment

Aggregates go to docs/position_sizing/results. Per-path results stay in --scratch.
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

from pts.research.position_sizing import engine, envs, summary  # noqa: E402

NAMES = (
    "cash buyhold ew fixed60 cap15 noadd invvol erc minvar voltarget ddcontrol event simple "
    "kelly100 kelly50 kelly25 bayes100 bayes50 robust linear_sig kelly_sig kelly_conf shuffled_sig "
    "oracle100 oracle50"
).split()
OUT = Path(__file__).resolve().parents[1] / "docs/position_sizing/results"
DEV_SEED, EVAL_SEED = 9100, 510000
CHUNK = 50

# (label, rule, comparator): comparator is a rule or "@rule", equal weight at that rule's exposure
PRIMARY = [
    ("H1", "kelly50", "@kelly50"),
    ("H2", "kelly100", "kelly50"),
    ("H3", "bayes50", "@bayes50"),
    ("H4", "robust", "@robust"),
    ("H5", "erc", "ew"),
    ("H6", "voltarget", "@voltarget"),
    ("H7", "ddcontrol", "@ddcontrol"),
    ("H8", "event", "ew"),
    ("H9", "linear_sig", "ew"),
    ("H10", "kelly_sig", "linear_sig"),
    ("H11", "buyhold", "ew"),
    ("H12", "bayes50", "simple"),
]


def job(args):
    env, seed, paths = args
    res = engine.evaluate(envs.generate(env, seed, paths), NAMES)
    return env.name, {k: v.astype(np.float32) for k, v in res.items()}


def primary(res: dict) -> list[dict]:
    L, D, E = (summary.IX[k] for k in ("log_growth", "max_dd", "exposure"))
    rows = []
    for label, rule, comp in PRIMARY:
        a = res[rule]
        b = engine.matched(res, min(res[comp[1:]][:, E].mean(), 1)) if comp[0] == "@" else res[comp]
        g = summary.paired(a[:, L], b[:, L], 1 - 0.05 / len(PRIMARY))
        d = summary.paired(a[:, D], b[:, D], 1 - 0.05 / len(PRIMARY))
        rows.append(
            {
                "id": label,
                "rule": rule,
                "comparator": comp,
                "growth": g,
                "max_dd": d,
                "verdict": summary.verdict(g["lo"], g["hi"]),
            }
        )
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["dev", "eval"])
    ap.add_argument("--env")
    ap.add_argument("--paths", type=int)
    ap.add_argument("--scratch", type=Path, default=Path("/tmp/ps_scratch"))
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    dev = a.stage == "dev"
    todo = [
        e for e in (envs.DEVELOPMENT if dev else envs.EVALUATION) if not a.env or e.name in a.env.split(",")
    ]
    seed = DEV_SEED if dev else EVAL_SEED
    jobs = []
    for e in todo:
        paths = a.paths or (400 if dev else 4000 if e.name == "mixed" else 1000)
        jobs += [(e, seed + i, CHUNK) for i in range(paths // CHUNK)]
    parts: dict[str, list] = {e.name: [] for e in todo}
    a.scratch.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(a.workers) as ex:
        for name, r in ex.map(job, jobs):
            parts[name].append(r)
    OUT.mkdir(parents=True, exist_ok=True)
    dev_file = OUT / "development.json"
    dev_exp = None
    if not dev and dev_file.exists():
        d = json.loads(dev_file.read_text())["environments"]["dev_mixed"]["rules"]
        dev_exp = {k: v["exposure"] for k, v in d.items()}
    for e in todo:
        res = {k: np.concatenate([p[k] for p in parts[e.name]]).astype(float) for k in parts[e.name][0]}
        np.savez_compressed(
            a.scratch / f"{a.stage}_{e.name}.npz", **{k: v.astype(np.float32) for k, v in res.items()}
        )
        row = {
            "paths": len(res["ew"]),
            "rules": summary.summarise(res, NAMES, dev_exp),
            "comparisons": primary(res),
        }
        (a.scratch / f"{a.stage}_{e.name}.json").write_text(json.dumps(row))
        print(e.name, len(res["ew"]), flush=True)
    order = envs.DEVELOPMENT if dev else envs.EVALUATION
    have = {e.name: a.scratch / f"{a.stage}_{e.name}.json" for e in order}
    if all(p.exists() for p in have.values()):
        body = {
            "stage": a.stage,
            "seed": seed,
            "cost_bp": 5.0,
            "environments": {k: json.loads(p.read_text()) for k, p in have.items()},
        }
        text = json.dumps(body, indent=1, default=float)
        (OUT / ("development.json" if dev else "evaluation.json")).write_text(text + "\n")


if __name__ == "__main__":
    main()
