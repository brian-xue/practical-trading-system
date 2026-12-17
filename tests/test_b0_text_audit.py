from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import b0_text_audit as audit  # noqa: E402
from test_b0_feasibility import install_fakes  # noqa: E402


def test_b0_audit_end_to_end(tmp_path, monkeypatch):
    install_fakes(audit.b0, monkeypatch)
    monkeypatch.setattr(audit, "load_snapshot", audit.b0.load_snapshot)
    monkeypatch.setattr(audit, "resolve_snapshot", audit.b0.resolve_snapshot)
    monkeypatch.setattr(audit.edgar, "SecClient", audit.b0.edgar.SecClient)
    args = ["--companies", "6", "--store", str(tmp_path / "store"), "--report-dir", str(tmp_path / "rep")]
    assert audit.main([*args, "--sizes", "3,6"]) == 0
    rep = json.loads((tmp_path / "rep" / "text_audit__test-xbrl.json").read_text())
    cap = rep["capacity"]["measured_60_companies"]
    assert cap["documents_on_disk"] == 36 and cap["gzip_bytes_on_disk"] > 0
    # the fake documents repeat one sentence, so they compress far below their raw size
    assert cap["compression_ratio"] > 3 and cap["raw_bytes"] > cap["gzip_bytes_on_disk"]
    assert rep["capacity"]["projection_full_sp500_2009_2021"]["documents"] > 0
    assert set(rep["boilerplate_scale"]["by_companies"]) == {"3", "6"}
    cd = rep["cosine_decomposition"]
    assert cd["pairs"] > 0
    allc = cd["all"]
    # same company year over year is more similar than another company the same year
    assert allc["cosine_raw_tf"]["median"] > allc["cosine_raw_tf_other_company"]["median"]
    assert rep["timestamps"]["acceptance_time_reading"]["used"] in {"eastern", "utc"}
    labels = (tmp_path / "rep" / "spot_check_labels__test-xbrl.csv").read_text().splitlines()
    assert labels[0].startswith("n,cik,accession,section") and len(labels) == 31
    # the label file is written once and never overwritten
    (tmp_path / "rep" / "spot_check_labels__test-xbrl.csv").write_text("kept\n")
    audit.main([*args, "--sizes", "3,6"])
    assert (tmp_path / "rep" / "spot_check_labels__test-xbrl.csv").read_text() == "kept\n"
