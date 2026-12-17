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


def test_stratified_extension_keeps_pilot_and_follows_strata():
    strata = {c: ("D" if c < 70 else "H" if c < 90 else "I") for c in range(100)}
    pilot = list(range(0, 100, 10))  # 10 companies: 7 D, 2 H, 1 I
    add = audit.b0.stratified_extension(strata, pilot, 40, seed=7)
    assert len(add) == 30 and not set(add) & set(pilot)
    # the 90 companies outside the pilot are 63 D, 18 H, 9 I -> 21, 6, 3 of 30
    got = {g: sum(strata[c] == g for c in add) for g in "DHI"}
    assert got == {"D": 21, "H": 6, "I": 3}
    assert add == audit.b0.stratified_extension(strata, pilot, 40, seed=7)  # reproducible
    assert audit.b0.stratified_extension(strata, pilot, 5, seed=7) == []


def test_b0_audit_extended_run_is_separate(tmp_path, monkeypatch):
    install_fakes(audit.b0, monkeypatch)
    monkeypatch.setattr(audit, "load_snapshot", audit.b0.load_snapshot)
    monkeypatch.setattr(audit, "resolve_snapshot", audit.b0.resolve_snapshot)
    monkeypatch.setattr(audit.edgar, "SecClient", audit.b0.edgar.SecClient)
    rep_dir = tmp_path / "rep"
    args = ["--companies", "3", "--store", str(tmp_path / "store"), "--report-dir", str(rep_dir)]
    assert audit.main([*args, "--extend-to", "6", "--sizes", "3,4,5,6"]) == 0
    rep = json.loads((rep_dir / "text_audit__test-xbrl__n6.json").read_text())
    assert rep["sample"]["pilot"] == 3 and rep["sample"]["added"] == 3
    assert rep["boilerplate_scale"]["projection"]["companies_projected"] == 500
    crit = rep["amendment_4_criteria"]
    assert set(crit) >= {"projected_median_boilerplate_under_5pct", "all_pass"}
    assert "calendar_year_lookahead" in rep["corpus_window_comparison"]["by_mode"]
    # the pilot's 30-section label file is never written by an extended run
    assert not (rep_dir / "spot_check_labels__test-xbrl.csv").exists()
