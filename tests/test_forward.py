import json
from datetime import UTC, datetime

import pandas as pd
import pytest

from pts import forward


def _frames():
    p = pd.DataFrame({"symbol": ["B", "A"], "score": [0.2, 0.9]})
    w = pd.DataFrame({"symbol": ["A", "B"], "weight": [0.6, 0.4]})
    return p, w


def test_write_and_verify(tmp_path):
    p, w = _frames()
    log = tmp_path / "forward_hashes.jsonl"
    kw = dict(
        signal_id="E1",
        predictions=p,
        weights=w,
        model_version="v1",
        snapshot_id="snap",
        private_root=tmp_path / "private",
        public_log=log,
    )
    e = forward.write_record(
        decision_date="2027-01-05", data_through="2027-01-04", now=datetime(2027, 1, 5, 15, tzinfo=UTC), **kw
    )
    assert len(e["sha256"]) == 64
    public = log.read_text()
    assert "0.9" not in public and "weights" not in public  # only the hash is public
    assert forward.verify(tmp_path / "private", log) == {"records": 1, "logged": 1, "problems": []}
    with pytest.raises(FileExistsError):
        forward.write_record(
            decision_date="2027-01-05", data_through="2027-01-04", now=datetime(2027, 1, 5, tzinfo=UTC), **kw
        )
    f = tmp_path / "private" / "E1" / "2027-01-05.json"
    rec = json.loads(f.read_text())
    rec["weights"][0]["weight"] = 0.9
    f.write_text(json.dumps(rec))
    assert forward.verify(tmp_path / "private", log)["problems"] == ["hash mismatch: ('E1', '2027-01-05')"]


def test_rules(tmp_path):
    p, w = _frames()
    kw = dict(
        signal_id="E1",
        predictions=p,
        weights=w,
        model_version="v1",
        snapshot_id="s",
        private_root=tmp_path,
        public_log=tmp_path / "log.jsonl",
    )
    with pytest.raises(ValueError, match="starts 2027"):
        forward.write_record(decision_date="2026-12-30", data_through="2026-12-29", **kw)
    with pytest.raises(ValueError, match="after the decision date"):
        forward.write_record(
            decision_date="2027-01-05", data_through="2027-01-06", now=datetime(2027, 1, 5, tzinfo=UTC), **kw
        )
    with pytest.raises(ValueError, match="never after"):
        forward.write_record(
            decision_date="2027-01-05",
            data_through="2027-01-04",
            now=datetime(2027, 1, 7, 15, tzinfo=UTC),
            **kw,
        )
    dup = pd.DataFrame({"symbol": ["A", "A"], "score": [1, 2]})
    with pytest.raises(ValueError, match="duplicate"):
        forward.write_record(
            decision_date="2027-01-05",
            data_through="2027-01-04",
            now=datetime(2027, 1, 5, tzinfo=UTC),
            **{**kw, "predictions": dup},
        )
