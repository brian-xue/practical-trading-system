from datetime import UTC, datetime

import pandas as pd
import pytest

from pts import forward_registry as reg


def _paths(tmp_path):
    spec = tmp_path / "SPEC.md"
    spec.write_text("frozen spec v1\n")
    return dict(log=tmp_path / "specs.jsonl", event_log=tmp_path / "events.jsonl"), spec


def _rec(tmp_path, signal, day, now, **logs):
    return reg.write_registered_record(
        signal_id=signal,
        decision_date=day,
        predictions=pd.DataFrame({"symbol": ["SPY"], "score": [0.1]}),
        weights=pd.DataFrame({"symbol": ["SPY"], "weight": [1.0]}),
        model_version="m",
        snapshot_id="s",
        data_through=day,
        private_root=tmp_path / "priv",
        public_log=tmp_path / "hashes.jsonl",
        now=now,
        **logs,
    )


def test_freeze_activation_and_records(tmp_path):
    logs, spec = _paths(tmp_path)
    frozen = datetime(2026, 12, 20, 15, tzinfo=UTC)
    with pytest.raises(reg.SpecError):  # activation before the forward start
        reg.freeze_spec(
            strategy_id="D0",
            version="v1",
            signal_id="d0",
            spec_path=spec,
            activation_date="2026-12-31",
            now=frozen,
            **logs,
        )
    with pytest.raises(reg.SpecError):  # activation the same day as the freeze
        reg.freeze_spec(
            strategy_id="D0",
            version="v1",
            signal_id="d0",
            spec_path=spec,
            activation_date="2027-01-04",
            now=datetime(2027, 1, 4, 15, tzinfo=UTC),
            **logs,
        )
    s = reg.freeze_spec(
        strategy_id="D0",
        version="v1",
        signal_id="d0",
        spec_path=spec,
        activation_date="2027-01-04",
        now=frozen,
        **logs,
    )
    assert len(s["spec_sha256"]) == 64
    with pytest.raises(reg.SpecError):  # a frozen version is never re-frozen
        reg.freeze_spec(
            strategy_id="D0",
            version="v1",
            signal_id="d0b",
            spec_path=spec,
            activation_date="2027-02-01",
            now=frozen,
            **logs,
        )
    rl = dict(spec_log=logs["log"], event_log=logs["event_log"])
    with pytest.raises(reg.SpecError):  # before activation
        _rec(tmp_path, "d0", "2027-01-03", datetime(2027, 1, 3, 14, tzinfo=UTC), **rl)
    with pytest.raises(reg.SpecError):  # unregistered signal
        _rec(tmp_path, "other", "2027-01-05", datetime(2027, 1, 5, 14, tzinfo=UTC), **rl)
    e = _rec(tmp_path, "d0", "2027-01-05", datetime(2027, 1, 5, 14, tzinfo=UTC), **rl)
    assert len(e["sha256"]) == 64
    a = reg.audit(tmp_path / "priv", tmp_path / "hashes.jsonl", logs["log"], logs["event_log"])
    assert a["confirmation_records"] == {"D0@v1": 1} and a["hash_check"]["problems"] == []


def test_new_version_replaces_old_and_starts_a_new_record(tmp_path):
    logs, spec = _paths(tmp_path)
    t0 = datetime(2026, 12, 20, 15, tzinfo=UTC)
    reg.freeze_spec(
        strategy_id="X",
        version="v1",
        signal_id="x1",
        spec_path=spec,
        activation_date="2027-01-04",
        now=t0,
        **logs,
    )
    spec.write_text("frozen spec v2\n")
    with pytest.raises(reg.SpecError):  # must say which version it supersedes
        reg.freeze_spec(
            strategy_id="X",
            version="v2",
            signal_id="x2",
            spec_path=spec,
            activation_date="2027-03-01",
            now=datetime(2027, 2, 10, tzinfo=UTC),
            **logs,
        )
    reg.freeze_spec(
        strategy_id="X",
        version="v2",
        signal_id="x2",
        spec_path=spec,
        supersedes="v1",
        activation_date="2027-03-01",
        now=datetime(2027, 2, 10, tzinfo=UTC),
        **logs,
    )
    rl = dict(spec_log=logs["log"], event_log=logs["event_log"])
    assert reg.active_spec("x1", "2027-02-26", **rl)["version"] == "v1"
    with pytest.raises(reg.SpecError):  # v1 is replaced from v2's activation
        reg.active_spec("x1", "2027-03-01", **rl)
    assert reg.active_spec("x2", "2027-03-01", **rl)["version"] == "v2"
    with pytest.raises(reg.SpecError):  # v2's record does not reach back before its activation
        reg.active_spec("x2", "2027-02-26", **rl)


def test_events_are_append_only_and_not_backdated(tmp_path):
    logs, spec = _paths(tmp_path)
    reg.freeze_spec(
        strategy_id="X",
        version="v1",
        signal_id="x1",
        spec_path=spec,
        activation_date="2027-01-04",
        now=datetime(2026, 12, 20, tzinfo=UTC),
        **logs,
    )
    kw = dict(log=logs["event_log"], spec_log=logs["log"])
    with pytest.raises(reg.SpecError):
        reg.log_event(
            strategy_id="X",
            version="v1",
            kind="retire",
            event_date="2027-02-01",
            note="late",
            now=datetime(2027, 3, 1, tzinfo=UTC),
            **kw,
        )
    with pytest.raises(ValueError):
        reg.log_event(strategy_id="X", version="v1", kind="tweak", event_date="2027-03-01", note="", **kw)
    reg.log_event(
        strategy_id="X",
        version="v1",
        kind="data_correction",
        event_date="2027-03-01",
        note="vendor restated a close",
        affects=["2027-02-01"],
        now=datetime(2027, 3, 1, tzinfo=UTC),
        **kw,
    )
    reg.log_event(
        strategy_id="X",
        version="v1",
        kind="retire",
        event_date="2027-04-01",
        note="scheduled",
        now=datetime(2027, 3, 1, tzinfo=UTC),
        **kw,
    )
    assert [e["kind"] for e in reg.events(logs["event_log"])] == ["data_correction", "retire"]
    with pytest.raises(reg.SpecError):
        reg.active_spec("x1", "2027-04-01", spec_log=logs["log"], event_log=logs["event_log"])


def test_outcome_after_period_and_corrections_never_overwrite(tmp_path):
    logs, spec = _paths(tmp_path)
    reg.freeze_spec(
        strategy_id="D0",
        version="v1",
        signal_id="d0",
        spec_path=spec,
        activation_date="2027-01-04",
        now=datetime(2026, 12, 20, tzinfo=UTC),
        **logs,
    )
    _rec(
        tmp_path,
        "d0",
        "2027-01-05",
        datetime(2027, 1, 5, 14, tzinfo=UTC),
        spec_log=logs["log"],
        event_log=logs["event_log"],
    )
    kw = dict(
        signal_id="d0",
        decision_date="2027-01-05",
        private_root=tmp_path / "priv",
        public_log=tmp_path / "outcomes.jsonl",
    )
    with pytest.raises(ValueError):  # the period has not ended yet
        reg.write_outcome(
            outcome_through="2027-02-05", values={"r": 0.01}, now=datetime(2027, 2, 5, 15, tzinfo=UTC), **kw
        )
    a = reg.write_outcome(
        outcome_through="2027-02-05", values={"r": 0.01}, now=datetime(2027, 2, 6, 15, tzinfo=UTC), **kw
    )
    b = reg.write_outcome(
        outcome_through="2027-02-05", values={"r": 0.012}, now=datetime(2027, 2, 9, 15, tzinfo=UTC), **kw
    )
    assert a["file"] != b["file"] and "corrections" in b["file"]
    assert (tmp_path / "priv" / a["file"]).exists() and (tmp_path / "priv" / b["file"]).exists()
    with pytest.raises(reg.SpecError):  # no record, no outcome
        reg.write_outcome(
            **{**kw, "decision_date": "2027-01-06"},
            outcome_through="2027-02-06",
            values={},
            now=datetime(2027, 3, 1, tzinfo=UTC),
        )
