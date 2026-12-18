"""Real-mode safeguards of scripts/c1_primary.py, exercised on synthetic data in a temporary
repository: frozen parameters, binding artifacts, preflight checks and ledger integrity. No test
here reads market data, and the repository's own pre-registration stays unfrozen."""

import copy
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import c1_primary as cp  # noqa: E402

DRAWS = 200


def _manifest(tag: str, ok: bool = True) -> dict:
    hashes = {"bars": hashlib.sha256(tag.encode()).hexdigest()}
    combined = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:12]
    sid = f"20990101-{combined if ok else '0' * 12}"
    return {"snapshot_id": sid, "datasets": {"bars": {"content_sha256": hashes["bars"]}}}


class Repo:
    """A throwaway repository root with a frozen pre-registration for synthetic inputs."""

    def __init__(self, tmp: Path, monkeypatch, **cfg_changes):
        self.tmp, self.mp = tmp, monkeypatch
        self.events, self.px, self.bench, self.scen = cp.synthetic_inputs(seed=3)
        self.manifests = {k: _manifest(k) for k in ("filings", "prices", "benchmarks")}
        (tmp / "reports" / "c0").mkdir(parents=True)
        (tmp / "configs").mkdir()
        (tmp / "configs" / "corrections.yaml").write_text("corrections: []\n")
        (tmp / "reports" / "sec.json").write_text('{"rows": []}')
        counts = {h: int((self.events["hypothesis"] == h).sum()) for h in cp.HYPS}
        c0 = {
            "facts_snapshot": self.manifests["filings"]["snapshot_id"],
            "base": {"price_panel": self.manifests["prices"]["snapshot_id"]},
            "families": {
                "material_agreements": {"subtypes": {"core": {"mean": {"events": counts["H-E1"]}}}},
                "new_obligations": {
                    "subtypes": {"direct_obligation_2_03": {"mean": {"events": counts["H-N2"]}}}
                },
            },
        }
        self.c0_path = tmp / "reports" / "c0" / "eligible_power__bind.json"
        self.c0_path.write_text(json.dumps(c0))
        cfg = copy.deepcopy(cp.load_config())
        cfg["prereg_file"] = "prereg.md"
        cfg["price_corrections_file"] = "configs/corrections.yaml"
        cfg["delisting_sec_resolution"] = "reports/sec.json"
        cfg["snapshots"] = {k: m["snapshot_id"] for k, m in self.manifests.items()}
        cfg["inference"]["bootstrap_draws"] = DRAWS
        cfg["binding"] = {
            "c0_report": "reports/c0/eligible_power__bind.json",
            "c0_report_sha256": cp.file_sha256(self.c0_path),
            "expected_events": counts,
            "event_set_sha256": cp.event_set_sha256(self.events),
            "price_corrections_sha256": cp.file_sha256(tmp / "configs" / "corrections.yaml"),
            "required_price_corrections": [],
            "delisting_sec_resolution_sha256": cp.file_sha256(tmp / "reports" / "sec.json"),
        }
        for k, v in cfg_changes.items():
            cfg[k] = v
        self.cfg = cfg
        self.freeze(cfg)
        self.calls = {"real_inputs": 0, "run_pipeline": 0}
        monkeypatch.setattr(cp, "ROOT", tmp)
        monkeypatch.setattr(cp, "OUT", tmp / "reports" / "c1")
        monkeypatch.setattr(cp, "LEDGER", tmp / "ledger" / "trials.jsonl")
        monkeypatch.setattr(cp, "CONFIG", tmp / "config.yaml")
        monkeypatch.setattr(
            cp.ledger, "git_info", lambda *_: {"commit": "abc123", "dirty": False, "dirty_files": []}
        )
        monkeypatch.setattr(cp, "real_inputs", self._real_inputs)
        real_pipeline = cp.run_pipeline

        def counting_pipeline(*args, **kw):
            self.calls["run_pipeline"] += 1
            return real_pipeline(*args, **kw)

        monkeypatch.setattr(cp, "run_pipeline", counting_pipeline)

    def freeze(self, cfg: dict, cfg_sha: str | None = None) -> None:
        (self.tmp / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
        sha = cfg_sha or cp.config_sha256(cfg)
        (self.tmp / "prereg.md").write_text(f"# C-1\n\nStatus: FROZEN 2026-12-20\n\nconfig sha256: `{sha}`\n")
        self.prereg_sha = cp.file_sha256(self.tmp / "prereg.md")

    def _real_inputs(self, cfg):
        self.calls["real_inputs"] += 1
        meta = {
            "filings_snapshot": self.manifests["filings"]["snapshot_id"],
            "prices_snapshot": self.manifests["prices"]["snapshot_id"],
            "benchmarks_snapshot": self.manifests["benchmarks"]["snapshot_id"],
            "snapshot_identity": {k: cp.snapshot_identity(m) for k, m in self.manifests.items()},
            "price_corrections_applied": [],
        }
        return self.events, self.px, self.bench, self.scen, None, meta

    def preflight(self, **kw):
        _e, _p, _b, _s, _f, meta = self._real_inputs(self.cfg)
        return cp.preflight(self.events, self.px, self.bench, self.cfg, meta, require_bound=True, **kw)

    def ledger_rows(self) -> list[dict]:
        p = self.tmp / "ledger" / "trials.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def real(self, *extra):
        return cp.main(["real", "--prereg-sha256", self.prereg_sha, *extra])


# ---------------------------------------------------------------- frozen parameters


@pytest.mark.parametrize(
    "flag",
    [["--draws", "10000"], ["--draws", str(DRAWS)], ["--seed", "1"], ["--config", "x.yaml"], ["--out", "o"]],
)
def test_real_mode_rejects_parameter_overrides_before_any_input(tmp_path, monkeypatch, flag):
    r = Repo(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="cannot be used in real mode"):
        r.real(*flag)
    assert r.calls == {"real_inputs": 0, "run_pipeline": 0}
    assert r.ledger_rows() == []


def test_draws_is_synthetic_only_and_repeat_flag_real_only(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="synthetic mode only"):
        cp.main(["inputs", "--draws", "5"])
    with pytest.raises(SystemExit, match="real mode only"):
        cp.main(["plan", "--repeat-after-failed-attempt", "C1-0001"])
    assert r.calls["real_inputs"] == 0


def test_real_run_uses_the_frozen_draws_and_records_parameters(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    assert r.real() == 0
    rep = json.loads(next((tmp_path / "reports" / "c1").glob("c1_primary__*.json")).read_text())
    eff = rep["effective_parameters"]
    assert eff["bootstrap_draws"] == r.cfg["inference"]["bootstrap_draws"] == DRAWS
    assert (
        eff["seed"] == r.cfg["inference"]["seed"]
        and eff["block_months"] == r.cfg["inference"]["block_months"]
    )
    assert rep["inference"]["bootstrap_maxt"]["draws"] == DRAWS
    assert rep["config_sha256"] == cp.config_sha256(r.cfg)
    assert rep["prereg_sha256"] == r.prereg_sha
    assert rep["git"]["commit"] == "abc123"
    assert rep["binding"]["event_set_sha256"] == cp.event_set_sha256(r.events)
    assert set(rep["snapshot_identity"]) == {"filings", "prices", "benchmarks"}


# ---------------------------------------------------------------- hashes and snapshots


def test_wrong_prereg_hash_and_wrong_config_hash_are_refused(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="does not match the pre-registration"):
        cp.main(["real", "--prereg-sha256", "0" * 64])
    r.freeze(r.cfg, cfg_sha="1" * 64)
    with pytest.raises(SystemExit, match="config hash"):
        r.real()
    assert r.calls == {"real_inputs": 0, "run_pipeline": 0}


def test_mutable_snapshot_alias_is_refused(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    cfg = copy.deepcopy(r.cfg)
    cfg["snapshots"]["prices"] = "latest:sp500_daily_v1_patch2"
    r.freeze(cfg)
    with pytest.raises(SystemExit, match="mutable snapshot"):
        r.real()
    assert r.calls["real_inputs"] == 0


def test_modified_binding_report_is_refused(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    r.c0_path.write_text(r.c0_path.read_text().replace("}", " }", 1))
    with pytest.raises(SystemExit, match="was modified"):
        r.real()
    with pytest.raises(SystemExit, match="was modified"):
        cp.plan(r.cfg)
    assert r.calls["real_inputs"] == 0


def test_binding_report_on_other_snapshots_is_refused(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    rep = json.loads(r.c0_path.read_text())
    rep["base"]["price_panel"] = "20990101-ffffffffffff"
    r.c0_path.write_text(json.dumps(rep))
    cfg = copy.deepcopy(r.cfg)
    cfg["binding"]["c0_report_sha256"] = cp.file_sha256(r.c0_path)
    with pytest.raises(SystemExit, match="price panel"):
        cp.plan(cfg)


def test_snapshot_identity_mismatch_is_a_preflight_problem(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    r.manifests["prices"] = _manifest("other")  # a different, internally consistent snapshot
    pf = r.preflight()
    assert any("snapshot prices: loaded" in p for p in pf["problems"])
    r.manifests["prices"] = _manifest("prices", ok=False)  # id does not match its content
    r.cfg["snapshots"]["prices"] = r.manifests["prices"]["snapshot_id"]
    pf = r.preflight()
    assert any("does not match its content" in p for p in pf["problems"])


def test_changed_corrections_file_or_missing_correction_is_a_problem(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    (tmp_path / "configs" / "corrections.yaml").write_text("corrections: [] # edited\n")
    assert any("corrections.yaml" in p for p in r.preflight()["problems"])
    (tmp_path / "configs" / "corrections.yaml").write_text("corrections: []\n")
    r.cfg["binding"]["required_price_corrections"] = ["WYND"]
    assert any("price corrections applied" in p for p in r.preflight()["problems"])


def test_plan_ignores_file_modification_times(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    first = cp.plan(r.cfg)
    decoy = json.loads(r.c0_path.read_text())
    decoy["families"]["material_agreements"]["subtypes"]["core"]["mean"]["events"] = 9999
    newer = tmp_path / "reports" / "c0" / "eligible_power__zzzz.json"
    newer.write_text(json.dumps(decoy))
    os.utime(r.c0_path, (1_000_000, 1_000_000))
    os.utime(newer, (4_000_000_000, 4_000_000_000))
    second = cp.plan(r.cfg)
    assert first == second
    assert second["events"] == r.cfg["binding"]["expected_events"]
    assert second["source"].endswith("eligible_power__bind.json")


def test_repository_config_is_immutable_and_its_binding_report_verifies():
    cfg = cp.load_config()
    assert not any(cp.is_mutable_ref(v) for v in cfg["snapshots"].values())
    _rep, n, _p = cp.load_binding_report(cfg)
    assert n == {"H-E1": 1424, "H-N2": 2144} == cfg["binding"]["expected_events"]
    assert cp.file_sha256(ROOT / cfg["price_corrections_file"]) == cfg["binding"]["price_corrections_sha256"]
    sec = ROOT / cfg["delisting_sec_resolution"]
    assert cp.file_sha256(sec) == cfg["binding"]["delisting_sec_resolution_sha256"]


# ---------------------------------------------------------------- events and prices


def test_count_mismatch_and_equal_count_identity_mismatch(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    assert r.preflight()["ok"]
    r.events = r.events.iloc[1:].reset_index(drop=True)
    assert any("event counts" in p for p in r.preflight()["problems"])
    (tmp_path / "b").mkdir()
    r = Repo(tmp_path / "b", monkeypatch)
    sessions = r.px.close.index
    e = r.events.copy()
    i = e.index[e["hypothesis"] == "H-N2"][5]
    e.at[i, "entry"] = sessions[sessions.get_loc(e.at[i, "entry"]) + 1]
    r.events = e
    pf = r.preflight()
    assert pf["events"] == r.cfg["binding"]["expected_events"]
    assert any("event set" in p for p in pf["problems"])


def test_missing_or_invalid_entry_open_is_a_problem(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    e0, e1 = r.events.iloc[10], r.events.iloc[11]
    op = r.px.open.copy()
    op.at[e0.entry, e0.symbol] = np.nan
    op.at[e1.entry, e1.symbol] = 0.0
    r.px = cp.c1.Prices(open=op, close=r.px.close, volume=r.px.volume)
    pf = r.preflight()
    assert any(p.startswith("2 events without a finite positive entry open") for p in pf["problems"])


def test_missing_exit_prices_do_not_remove_entered_events(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    e = r.events[r.events["hypothesis"] == "H-N2"].iloc[3]
    close = r.px.close.copy()
    i = close.index.get_loc(e.entry)
    close.iloc[i + 2 :, close.columns.get_loc(e.symbol)] = np.nan  # stops trading after entry
    r.px = cp.c1.Prices(open=r.px.open, close=close, volume=r.px.volume)
    assert r.preflight()["ok"]  # exits are not an eligibility condition (Amendment 7)
    valued = cp.c1.value_events(r.events, r.px, r.bench, r.scen["primary"], window=21, late=10)
    assert len(valued) == len(r.events)
    assert valued.loc[valued["event_id"] == e.event_id, "exit_class"].iloc[0] != "exit_bar"


# ---------------------------------------------------------------- ledger and results


def test_failed_preflight_writes_no_trial_and_no_report(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    r.events = r.events.iloc[1:].reset_index(drop=True)
    with pytest.raises(SystemExit, match="refused before any return was computed"):
        r.real()
    assert r.calls["run_pipeline"] == 0
    assert r.ledger_rows() == []
    assert not list((tmp_path / "reports").glob("c1/c1_primary__*.json"))


def test_completed_run_is_logged_once_and_never_overwritten(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    assert r.real() == 0
    rows = r.ledger_rows()
    assert [x["hypothesis"] for x in rows] == ["C1", "C1-outcome"]
    assert rows[0]["status"] == "started" and rows[1]["status"] == "completed"
    assert rows[1]["attempt"] == rows[0]["trial_id"]
    report = tmp_path / rows[1]["report"]
    assert cp.file_sha256(report) == rows[1]["report_sha256"]
    before = report.read_bytes()
    with pytest.raises(SystemExit, match="already completed"):
        r.real()
    assert report.read_bytes() == before
    assert len(r.ledger_rows()) == 2 and r.calls["run_pipeline"] == 1


def test_existing_result_file_is_not_overwritten(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    out = tmp_path / "reports" / "c1"
    out.mkdir(parents=True)
    target = out / f"c1_primary__{r.cfg['snapshots']['prices']}__{r.prereg_sha[:12]}.json"
    target.write_text("{}")
    with pytest.raises(SystemExit, match="never overwritten"):
        r.real()
    assert target.read_text() == "{}" and r.calls["real_inputs"] == 0


def test_failed_run_is_recorded_and_a_repeat_must_be_named(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    real_pipeline = cp.run_pipeline

    def boom(*a, **k):
        raise RuntimeError("out of memory")

    monkeypatch.setattr(cp, "run_pipeline", boom)
    with pytest.raises(RuntimeError, match="out of memory"):
        r.real()
    rows = r.ledger_rows()
    assert [(x["hypothesis"], x["status"]) for x in rows] == [("C1", "started"), ("C1-outcome", "failed")]
    assert not list((tmp_path / "reports").glob("c1/c1_primary__*.json"))
    monkeypatch.setattr(cp, "run_pipeline", real_pipeline)
    with pytest.raises(SystemExit, match="did not complete"):
        r.real()
    with pytest.raises(SystemExit, match="not an unfinished"):
        r.real("--repeat-after-failed-attempt", "C1-0099")
    assert r.real("--repeat-after-failed-attempt", rows[0]["trial_id"]) == 0
    rows = r.ledger_rows()
    assert rows[2]["repeat_of"] == rows[0]["trial_id"] and rows[3]["status"] == "completed"


def test_dirty_tree_is_refused(tmp_path, monkeypatch):
    r = Repo(tmp_path, monkeypatch)
    monkeypatch.setattr(
        cp.ledger, "git_info", lambda *_: {"commit": "abc", "dirty": True, "dirty_files": ["x.py"]}
    )
    with pytest.raises(SystemExit, match="clean commit"):
        r.real()
    assert r.calls["real_inputs"] == 0
