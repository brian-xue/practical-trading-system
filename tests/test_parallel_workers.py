"""Parallel cloud workers: separate shards, merged later into one numbered ledger."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from pts import ledger

ROOT = Path(__file__).resolve().parents[1]


def _rec(run_id: str, hyp: str = "H-9", h: str = "c1") -> dict:
    return {
        "hypothesis": hyp,
        "experiment": "x",
        "run_id": run_id,
        "config_hash": h,
        "data_snapshot": "s1",
        "git": {"commit": "abc"},
    }


def test_worker_id_validation(monkeypatch):
    monkeypatch.setenv("PTS_WORKER_ID", "job-1_a")
    assert ledger.worker_id() == "job-1_a"
    monkeypatch.setenv("PTS_WORKER_ID", "../evil")
    with pytest.raises(ValueError):
        ledger.worker_id()
    monkeypatch.delenv("PTS_WORKER_ID")
    assert ledger.worker_id() is None


def test_shards_merge_in_run_order_and_only_once(tmp_path):
    main = tmp_path / "trials.jsonl"
    ledger.append_trial(_rec("r0"), main)  # H-9-0001 already there
    sd = tmp_path / "shards"
    a = ledger.append_shard_record(_rec("r2"), "wA", sd)
    b = ledger.append_shard_record(_rec("r1"), "wB", sd)
    assert a["trial_id"].startswith("H-9-pending-") and a["trial_number_in_hypothesis"] is None
    shards = sorted(sd.glob("*.jsonl"))
    merged = ledger.merge_shards(shards, main)
    # numbered after the existing trial, in the order the runs were logged
    assert [m["run_id"] for m in merged] == [a["run_id"], b["run_id"]]
    assert [m["trial_id"] for m in merged] == ["H-9-0002", "H-9-0003"]
    assert merged[0]["provisional_trial_id"] == a["trial_id"] and merged[0]["worker"] == "wA"
    assert ledger.merge_shards(shards, main) == []  # second merge is a no-op
    assert len(ledger.read_trials(main)) == 3


def test_find_done_matches_config_data_and_commit(tmp_path):
    p = tmp_path / "s.jsonl"
    p.write_text(json.dumps({**_rec("r1"), "trial_id": "t"}) + "\n")
    assert ledger.find_done("c1", "s1", "abc", [p])["trial_id"] == "t"
    assert ledger.find_done("c1", "s1", "other-commit", [p]) is None
    assert ledger.find_done("c2", "s1", "abc", [p]) is None


def _run_dir(d: Path, sharpe: float, scale: float, fills: int = 10) -> Path:
    d.mkdir()
    rec = {
        "config_hash": "c",
        "data_snapshot": "s",
        "git": {"commit": "abc"},
        "results": {"strategy": {"sharpe": sharpe, "n_fills": fills}},
    }
    (d / "record.json").write_text(json.dumps(rec))
    idx = pd.bdate_range("2020-01-01", periods=5)
    eq = pd.DataFrame({"strategy": [1.0, 1.01, 1.02, 1.0, 1.03]}, index=idx) * scale
    eq.to_parquet(d / "equity.parquet")
    return d


def _compare(a: Path, b: Path) -> int:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/compare_runs.py"), str(a), str(b)],
        capture_output=True,
        text=True,
    ).returncode


def test_compare_runs_tolerates_float_noise_but_not_real_differences(tmp_path):
    base = _run_dir(tmp_path / "a", 0.5, 1.0)
    assert _compare(base, _run_dir(tmp_path / "b", 0.50000001, 1.0 + 1e-12)) == 0
    assert _compare(base, _run_dir(tmp_path / "c", 0.5, 1.001)) == 1
    assert _compare(base, _run_dir(tmp_path / "d", 0.5, 1.0, fills=11)) == 1


def test_compare_runs_pairs_worker_runs_with_newest_local_run(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    _run_dir(runs / "20261201T000000Z-c0000000", 0.4, 1.001)  # older local run, ignored
    _run_dir(runs / "20261202T000000Z-c0000000", 0.5, 1.0)
    _run_dir(runs / "20261212T050000Z-c0000000-h1-repro", 0.5, 1.0 + 1e-12)
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts/compare_runs.py"), "--worker", "h1-repro", "--runs", str(runs)],
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, out.stdout
    assert "20261202T000000Z-c0000000 vs 20261212T050000Z-c0000000-h1-repro: agree" in out.stdout


def test_runs_match_when_only_the_snapshot_selector_differs(tmp_path):
    """Mac runs said "latest:..."; the cloud job passed --snapshot <id>. Same experiment, same data."""
    base = {"name": "x", "data": {"snapshot": "latest:etf", "end": "2016-12-31"}, "strategy": {"a": 1}}
    pinned = {**base, "data": {"snapshot": "20261212-abc", "end": "2016-12-31"}}
    assert ledger.config_hash(base) != ledger.config_hash(pinned)
    assert ledger.experiment_hash(base) == ledger.experiment_hash(pinned)
    other_end = {**base, "data": {"snapshot": "latest:etf", "end": "2026-12-31"}}
    assert ledger.experiment_hash(base) != ledger.experiment_hash(other_end)

    runs = tmp_path / "runs"
    runs.mkdir()
    for name, cfg in (("20261212T034117Z-053be0a9", base), ("20261212T053216Z-9acde75a-w1", pinned)):
        d = _run_dir(runs / name, 0.7, 1.0)
        rec = json.loads((d / "record.json").read_text())
        rec.update(config=cfg, config_hash=ledger.config_hash(cfg))
        (d / "record.json").write_text(json.dumps(rec))
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts/compare_runs.py"), "--worker", "w1", "--runs", str(runs)],
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, out.stdout + out.stderr

    p = tmp_path / "l.jsonl"
    p.write_text(
        json.dumps(
            {
                "trial_id": "t",
                "config": base,
                "config_hash": ledger.config_hash(base),
                "data_snapshot": "s1",
                "git": {"commit": "abc"},
            }
        )
        + "\n"
    )
    assert ledger.find_done(ledger.experiment_hash(pinned), "s1", "abc", [p])["trial_id"] == "t"
