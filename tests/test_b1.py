"""B-1a / B-1b: point-in-time features, temporal boundaries, decisions and real-mode guards.

Everything here runs on synthetic data or temporary fixtures; no real outcome is read.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import b1_run  # noqa: E402

from pts import run_guard as rg  # noqa: E402
from pts.text import b1_corpus as bc  # noqa: E402
from pts.text import b1_eval as be  # noqa: E402
from pts.text import b1_features as bf  # noqa: E402
from pts.text import b1_synthetic as bs  # noqa: E402
from pts.text import pit  # noqa: E402

# ----------------------------------------------------------------------------- features


def _filings(n=40, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        for y in (2018, 2019):
            rows.append(
                {
                    "cik": 100 + i,
                    "accession": f"{i}-{y}",
                    "base_form": "10-K",
                    "report_date": pd.Timestamp(y - 1, 12, 31),
                    "usable_session": pd.Timestamp(y, 3, 1) + pd.Timedelta(days=int(rng.integers(0, 20))),
                    "is_amendment": False,
                    "v": float(rng.normal()),
                }
            )
    return pd.DataFrame(rows)


def test_cohort_ranks_ignore_later_filings():
    f = _filings()
    asof = pd.Timestamp("2018-03-25")
    before = bf.cohort_ranks(f, asof, "v", 30)
    later = f.copy()
    extra = later[later["accession"].str.endswith("2019")].copy()
    extra["accession"] += "-x"
    extra["usable_session"] = pd.Timestamp("2018-06-01")  # usable after asof, same cohort
    extra["report_date"] = pd.Timestamp("2017-12-31")
    after = bf.cohort_ranks(pd.concat([later, extra]), asof, "v", 30)
    pd.testing.assert_series_equal(before.sort_index(), after.sort_index())
    assert before.between(-0.5, 0.5).all()


def test_small_cohort_pools_with_previous_quarter_or_gets_no_rank():
    f = _filings(n=20)
    assert bf.cohort_ranks(f, pd.Timestamp("2018-12-31"), "v", 30).empty


def test_monthly_signal_max_age_and_no_fallback_and_amendments():
    f = _filings()
    amend = f.iloc[[0]].copy()
    amend["accession"] = "amend"
    amend["is_amendment"] = True
    amend["usable_session"] = pd.Timestamp("2018-04-15")
    amend["v"] = 99.0
    f = pd.concat([f, amend], ignore_index=True)
    dates = pd.DatetimeIndex(["2018-04-30", "2018-08-31", "2018-10-31"])
    s = bf.monthly_signal(f, dates, "v", forms=("10-K",), max_age_days=183, min_cohort=30)
    assert "amend" not in set(s["accession"])
    assert set(s.loc[s["date"] == "2018-10-31", "cik"]) == set()  # every filing older than 183 days
    first = s[s["date"] == "2018-04-30"].set_index("cik")
    assert first["fresh"].all()
    assert not s[s["date"] == "2018-08-31"]["fresh"].any()


def test_monthly_signal_never_uses_a_filing_after_the_formation_date():
    f = _filings()
    s = bf.monthly_signal(f, pd.DatetimeIndex(["2018-03-10"]), "v", forms=("10-K",), min_cohort=1)
    used = f.set_index("accession")["usable_session"]
    assert (s["accession"].map(used) <= s["date"]).all()


def test_fiscal_change_flag():
    f = pd.DataFrame(
        {
            "accession": ["a1", "a2", "b1", "b2"],
            "report_date": pd.to_datetime(["2018-12-31", "2019-12-31", "2018-12-31", "2019-09-30"]),
            "prior": [None, "a1", None, "b1"],
        }
    )
    assert bf.fiscal_change_flag(f).tolist() == [False, False, False, True]


def test_pair_measures_count_unique_sentences():
    s = "The company faces significant competition in all markets. "
    cur = s * 3 + "New regulation may materially increase compliance costs for us."
    prior = s
    m = bf.pair_measures(cur, prior)
    assert m["sentences_current"] == 2  # duplicates count once
    assert m["new_share"] == pytest.approx(0.5)
    assert m["removed_share"] == pytest.approx(0.0)


# ----------------------------------------------------------------------------- corpus


def _texts(seed=0, n=60):
    rng = np.random.default_rng(seed)
    shared = [f"Shared boilerplate sentence number {k} about general risks we face." for k in range(5)]
    out = []
    for i in range(n):
        own = [f"Firm {i} specific sentence {k} describing a unique business matter today." for k in range(3)]
        pick = [shared[k] for k in range(5) if rng.random() < 0.6]
        out.append(
            (i % 15, pd.Timestamp("2017-01-01") + pd.Timedelta(days=int(10 * i)), " ".join(pick + own))
        )
    return out


def test_compact_boilerplate_matches_reference_index():
    docs = _texts()
    ref, comp = pit.BoilerplateIndex(min_firms=5), bc.CompactBoilerplate(min_firms=5)
    for firm, t, text in docs:
        ref.add(("10-K", "mdna"), firm, t, text)
        comp.add(("10-K", "mdna"), firm, t, text)
    comp.finalize()
    for _firm, t, text in docs:
        for s in pit.sentences(text):
            k = pit.sentence_key(s)
            assert ref.is_boilerplate(("10-K", "mdna"), k, t) == comp.is_boilerplate(("10-K", "mdna"), k, t)


def test_boilerplate_status_unchanged_when_later_documents_are_appended():
    docs = _texts()
    asof = docs[30][1]
    a = bc.CompactBoilerplate(min_firms=5)
    for firm, t, text in docs[:31]:
        a.add(("10-K", "mdna"), firm, t, text)
    a.finalize()
    b = bc.CompactBoilerplate(min_firms=5)
    for firm, t, text in docs:
        b.add(("10-K", "mdna"), firm, t, text)
    future = "A brand new sentence that every later firm repeats in its filing."
    for j in range(20):
        b.add(("10-K", "mdna"), 500 + j, asof + pd.Timedelta(days=5 + j), future)
    b.finalize()
    for _firm, _t, text in docs[:31]:
        assert a.strip(("10-K", "mdna"), text, asof) == b.strip(("10-K", "mdna"), text, asof)


def test_quarter_docfreq_uses_only_earlier_quarters():
    q = bc.QuarterDocFreq(12)
    q.add(("10-K", "mdna"), pd.Timestamp("2017-02-01"), "alpha beta gamma")
    before = q.known(("10-K", "mdna"), pd.Timestamp("2017-05-15"))
    q.add(("10-K", "mdna"), pd.Timestamp("2017-05-10"), "delta epsilon")  # same quarter as asof
    q.add(("10-K", "mdna"), pd.Timestamp("2018-01-10"), "zeta")
    after = q.known(("10-K", "mdna"), pd.Timestamp("2017-05-15"))
    assert before == after
    assert q.known(("10-K", "mdna"), pd.Timestamp("2017-02-15"))[1] == 0


# ----------------------------------------------------------------------------- volatility targets


def _returns(n_sessions=300, firms=(1, 2, 3), seed=0):
    sess = pd.bdate_range("2021-01-04", periods=n_sessions)
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.normal(0, 0.01, (n_sessions, len(firms))), index=sess, columns=list(firms))


def test_vol_targets_boundaries_and_reasons():
    R = _returns()
    last = R.index[200]
    R.iloc[100:110, 1] = np.nan  # firm 2: missing HAR inputs before origin 105
    R.iloc[61:110, 2] = np.nan  # firm 3: stops trading right after origin 60
    ev = pd.DataFrame(
        {
            "cik": [1, 1, 2, 3, 1, 9],
            "accession": ["ok", "late", "har", "gone", "short", "noprice"],
            "origin": [R.index[60], R.index[160], R.index[105], R.index[60], R.index[10], R.index[60]],
        }
    )
    v = be.vol_targets(R, ev, 63, last).set_index("accession")
    assert v.loc["ok", "eligible"] and np.isfinite(v.loc["ok", "y"])
    assert v.loc["ok", "window_end"] == R.index[123]
    assert v.loc["late", "reason"] == "window_past_discovery_end"
    assert v.loc["har", "reason"] == "har_inputs_missing"
    assert v.loc["gone", "reason"] == "outcome_missing" and v.loc["gone", "eligible"]
    assert v.loc["short", "reason"] == "har_history_short"
    assert v.loc["noprice", "reason"] == "no_price_series"
    assert (v.loc[v["eligible"], "window_end"] <= last).all()


def test_vol_targets_last_eligible_origin_comes_from_the_calendar():
    R = _returns()
    last = R.index[200]
    ev = pd.DataFrame({"cik": [1, 1], "accession": ["edge", "over"], "origin": [R.index[137], R.index[138]]})
    v = be.vol_targets(R, ev, 63, last).set_index("accession")
    assert v.loc["edge", "eligible"] and v.loc["edge", "window_end"] == last
    assert v.loc["over", "reason"] == "window_past_discovery_end"


def test_inputs_mode_reads_nothing_after_the_origin():
    R = _returns()
    poisoned = R.copy()
    poisoned.iloc[61:] = np.inf
    ev = pd.DataFrame({"cik": [1], "accession": ["a"], "origin": [R.index[60]]})
    v = be.vol_targets(poisoned, ev, 63, R.index[-1], read_outcomes=False)
    assert v.loc[0, "eligible"] and "y" not in v.columns
    clean = be.vol_targets(R, ev, 63, R.index[-1], read_outcomes=False)
    pd.testing.assert_frame_equal(v, clean)


def test_training_labels_must_have_matured():
    ends = pd.Series(pd.to_datetime(["2019-01-10", "2019-03-01", "2019-03-04"]))
    assert be.matured_mask(ends, pd.Timestamp("2019-03-01")).tolist() == [True, False, False]


def test_forecast_comparison_uses_identical_rows_and_matured_training():
    f, R = bs.b1b_world(3, "zero", n_firms=150)
    ev = bf.b1b_events(f, "new_share", 30)
    ev = ev[ev["origin"] >= "2017-01-01"]
    v = be.vol_targets(R, ev, 63, R.index[-1])
    e = v[v["eligible"] & v["y"].notna()]
    fc = be.forecast_comparison(e, 100, 4)
    assert fc["n"] > 0
    assert abs(fc["oos_r2_vs_har"]) < 0.05
    # labels that mature 400 days after their origin cannot train a forecast before then
    late = e.copy()
    late["window_end"] = pd.to_datetime(late["origin"]) + pd.Timedelta(days=400)
    fl = be.forecast_comparison(late, 100, 4)
    assert pd.Timestamp(fl["first_forecast"]) > pd.to_datetime(e["origin"]).min() + pd.Timedelta(days=400)


@pytest.mark.parametrize("mode,sign", [("positive", 1), ("negative", -1)])
def test_b1b_regression_finds_planted_effects(mode, sign):
    f, R = bs.b1b_world(5, mode, n_firms=200)
    ev = bf.b1b_events(f, "new_share", 30)
    ev = ev[ev["origin"] >= "2017-01-01"]
    v = be.vol_targets(R, ev, 63, R.index[-1])
    reg = be.b1b_regression(v[v["eligible"] & v["y"].notna()], 4)
    assert sign * reg["t"] > 3
    assert reg["df"] == reg["months"] - 1


def test_associated_feature_without_forecast_value_is_not_eligible():
    """Lagged world, seed 20: the rank of past volatility is significant against the linear HAR
    in sample, but adds no out-of-sample forecast value; it must not become a candidate."""
    f, R = bs.b1b_world(20, "lagged")
    ev = bf.b1b_events(f, "new_share", 30)
    ev = ev[ev["origin"] >= "2017-01-01"]
    v = be.vol_targets(R, ev, 63, R.index[-1])
    e = v[v["eligible"] & v["y"].notna()]
    reg = be.b1b_regression(e, 4)
    fc = be.forecast_comparison(e, 200, 4)
    assert reg["t"] > 2
    assert fc["se_improvement"]["p"] > 0.10
    out = be.classify(
        reg["t"],
        0.01,
        0.01,
        reg["beta_x"],
        0.10,
        None,
        {
            "forecast_secondary": fc["se_improvement"]["p"] < 0.10,
            "issuer_cluster_t": True,
            "positive_years": True,
        },
    )
    assert out["outcome"] != "eligible_prospective"


# ----------------------------------------------------------------------------- decisions


def test_classify_outcomes_are_exclusive_and_cover_intermediate_cases():
    ok = {"a": True}
    assert be.classify(0.3, 0.5, 0.5, 0.0, 0.1, {"equivalent": True}, ok)["outcome"] == "stop_equivalent"
    assert be.classify(0.3, 0.5, 0.5, 0.0, 0.1, {"equivalent": False}, ok)["outcome"] == "stop_insufficient"
    opp = be.classify(-2.5, 0.99, 0.99, -0.2, 0.1, None, ok)
    assert opp["outcome"] == "stop_insufficient" and opp["opposite_sign_beyond_critical"]
    assert be.classify(1.5, 0.07, 0.08, 0.2, 0.1, None, ok)["outcome"] == "inconclusive"
    assert (
        be.classify(3.0, 0.01, 0.20, 0.2, 0.1, None, ok)["outcome"] == "inconclusive"
    )  # bootstrap disagrees
    small = be.classify(3.0, 0.01, 0.01, 0.05, 0.1, None, ok, threshold_p=0.9)
    assert small["outcome"] == "supported_small" and not small["threshold_exceeded_with_confidence"]
    assert be.classify(3.0, 0.01, 0.01, 0.2, 0.1, None, {"a": False})["outcome"] == "supported_meaningful"
    top = be.classify(3.0, 0.01, 0.01, 0.2, 0.1, None, ok, threshold_p=0.2)
    assert top["outcome"] == "eligible_prospective" and not top["threshold_exceeded_with_confidence"]


def test_student_t_reference_is_more_conservative_with_few_months():
    assert be.t_sf(2.0, 15) > be.t_sf(2.0, None)
    assert be.tost_from(0.0, 0.05, 0.1, 15)["p"] > be.tost_from(0.0, 0.05, 0.1)["p"]


def test_power_helpers():
    assert be.power_one_sided(0.0, 1.0, 0.025) == pytest.approx(0.025, abs=1e-6)
    m = be.mde(0.01, 0.025)
    assert be.power_one_sided(m, 0.01, 0.025) == pytest.approx(0.8, abs=1e-3)


# ----------------------------------------------------------------------------- real-mode guards


def test_real_mode_refuses_scientific_overrides():
    for flag in (["--draws", "10000"], ["--seed", "1"], ["--config", "x.yaml"], ["--out", "/tmp/x"]):
        with pytest.raises(SystemExit, match="refused"):
            b1_run.main(["real", *flag])
    with pytest.raises(SystemExit, match="synthetic"):
        b1_run.main(["inputs", "--draws", "5"])


def test_mutable_refs_are_found():
    cfg = _unpinned_cfg()
    assert "text_corpus" in rg.mutable_refs(cfg["snapshots"])  # before pin
    assert rg.mutable_refs({"prices": "20261218-9f8669cb0850"}) == {}


def test_prereg_must_be_frozen_and_hash_must_match(tmp_path):
    p = tmp_path / "pre.md"
    p.write_text("# draft\n\nStatus: DRAFT, NOT FROZEN\n")
    with pytest.raises(SystemExit, match="refused"):
        rg.check_prereg_frozen(p, None, {})


def test_prior_attempts_and_overwrite(tmp_path):
    att = {"hypothesis": "B1", "experiment": "b1_primary"}
    trials = [
        {"trial_id": "B1-0001", **att},
        {"hypothesis": "B1-outcome", "attempt": "B1-0001", "status": "completed"},
    ]
    with pytest.raises(SystemExit, match="already completed"):
        rg.check_prior_attempts(trials, att, "B1-outcome", None)
    trials[1]["status"] = "failed"
    with pytest.raises(SystemExit, match="did not complete"):
        rg.check_prior_attempts(trials, att, "B1-outcome", None)
    rg.check_prior_attempts(trials, att, "B1-outcome", "B1-0001")
    (tmp_path / "r.json").write_text("{}")
    with pytest.raises(SystemExit, match="never overwritten"):
        rg.check_no_overwrite(tmp_path / "r.json")


def _fake_inputs():
    feats = pd.DataFrame(
        {"accession": ["a"], "usable_session": [pd.Timestamp("2018-01-05")], "fiscal_change": [False]}
    )
    sig = pd.DataFrame(
        {"date": [pd.Timestamp("2018-01-31")], "cik": [1], "sim_rank": [0.1], "sim_rank_accession": ["a"]}
    )
    ev = pd.DataFrame(
        {
            "cik": [1],
            "accession": ["k"],
            "origin": [pd.Timestamp("2018-03-01")],
            "eligible": [True],
            "window_end": [pd.Timestamp("2018-05-31")],
        }
    )
    ident = {"text_corpus": {"snapshot_id": "20261219-aaaaaaaaaaaa", "id_matches_content": True}}
    return {
        "identity": ident,
        "feats": feats,
        "signals": sig,
        "events": ev,
        "events_all": ev,
        "last_session": pd.Timestamp("2021-12-31"),
        "corpus_manifest": {},
        "dates": pd.DatetimeIndex([]),
    }


UNPINNED = ROOT / "tests" / "fixtures" / "b1_primary_unpinned.yaml"  # the config as it stood before pin


def _unpinned_cfg():
    return b1_run.load_config(UNPINNED)


def _frozen_cfg():
    cfg = b1_run.load_config()
    cfg["snapshots"] = {k: "20261219-aaaaaaaaaaaa" for k in cfg["snapshots"]}
    inp = _fake_inputs()
    cfg["binding"] = {
        "b1a_signal_set_sha256": b1_run.signal_set_sha(inp["signals"]),
        "b1b_event_set_sha256": b1_run.event_set_sha(inp["events"]),
        **{k: rg.file_sha256(ROOT / f) for k, f in b1_run.PINNED_FILES.items()},
    }
    return cfg


@pytest.fixture
def real_env(monkeypatch, tmp_path):
    led = tmp_path / "trials.jsonl"
    monkeypatch.setattr(b1_run, "LEDGER", led)
    monkeypatch.setattr(b1_run, "OUT", tmp_path / "out")
    monkeypatch.setattr(
        b1_run.ledger, "git_info", lambda root: {"commit": "abc", "dirty": False, "dirty_files": []}
    )
    monkeypatch.setattr(b1_run.rg, "check_prereg_frozen", lambda p, s, c: "f" * 64)
    return led


def test_failed_preflight_writes_no_trial(real_env, monkeypatch):
    cfg = _frozen_cfg()
    monkeypatch.setattr(b1_run, "real_inputs", lambda c, read_outcomes: _fake_inputs())
    monkeypatch.setattr(b1_run, "checks", lambda inp, c, require_bound: {"problems": ["event count differs"]})
    with pytest.raises(SystemExit, match="before any outcome"):
        b1_run.run_real(cfg, "x", "y", None)
    assert not real_env.exists()


def test_event_identity_mismatch_with_equal_counts_is_refused():
    cfg = _frozen_cfg()
    inp = _fake_inputs()
    inp["events"] = inp["events"].assign(accession=["other"])  # same count, different event
    chk = b1_run.checks(inp, cfg, require_bound=True)
    assert any("b1b_event_set_sha256" in p for p in chk["problems"])


def test_mutable_alias_and_missing_binding_are_problems_in_real_mode():
    cfg = _unpinned_cfg()
    chk = b1_run.checks(_fake_inputs(), cfg, require_bound=True)
    assert any("mutable alias" in p for p in chk["problems"])
    assert any("binding." in p for p in chk["problems"])
    soft = b1_run.checks(_fake_inputs(), cfg, require_bound=False)
    assert any("mutable alias" in p for p in soft["pending"])


def test_signal_using_a_future_filing_is_a_problem():
    cfg = _frozen_cfg()
    inp = _fake_inputs()
    inp["feats"]["usable_session"] = pd.Timestamp("2018-02-15")  # after the formation date
    assert any("not yet usable" in p for p in b1_run.checks(inp, cfg, require_bound=True)["problems"])


def test_failed_run_is_recorded_as_failed_and_blocks_a_silent_repeat(real_env, monkeypatch):
    cfg = _frozen_cfg()
    monkeypatch.setattr(
        b1_run, "real_inputs", lambda c, read_outcomes: {**_fake_inputs(), "panel": pd.DataFrame()}
    )
    monkeypatch.setattr(
        b1_run,
        "checks",
        lambda inp, c, require_bound: {
            "problems": [],
            "b1a_signal_set_sha256": "s",
            "b1b_event_set_sha256": "e",
        },
    )

    def boom(*a, **k):
        raise ValueError("synthetic failure")

    monkeypatch.setattr(b1_run.bp, "run_b1a", boom)
    with pytest.raises(ValueError):
        b1_run.run_real(cfg, "x", "y", None)
    rows = [json.loads(x) for x in real_env.read_text().splitlines()]
    assert [r["status"] for r in rows] == ["started", "failed"]
    with pytest.raises(SystemExit, match="did not complete"):
        b1_run.run_real(cfg, "x", "y", None)


def test_forecast_differential_weights_events_not_months():
    diff = np.r_[np.full(200, 0.1), [-5.0, -5.0]]
    month = np.r_[np.repeat([f"2019-{m:02d}" for m in range(1, 11)], 20), ["2019-11", "2019-12"]]
    r = be.event_mean_test(diff, month, 2)
    assert r["mean"] == pytest.approx((200 * 0.1 - 10) / 202)
    assert r["df"] == 11


def test_changed_price_correction_file_is_refused():
    cfg = _frozen_cfg()
    cfg["binding"]["price_corrections_sha256"] = "0" * 64
    chk = b1_run.checks(_fake_inputs(), cfg, require_bound=True)
    assert any("price_corrections_sha256" in p for p in chk["problems"])


def test_issuer_cluster_must_also_pass_when_required():
    ok = {"a": True}
    base = be.classify(3.0, 0.01, 0.01, 0.2, 0.1, None, ok, threshold_p=0.2)
    assert base["outcome"] == "eligible_prospective"
    weak = be.classify(3.0, 0.01, 0.01, 0.2, 0.1, None, ok, cluster_holm_p=0.20, require_cluster=True)
    assert weak["outcome"] == "inconclusive" and weak["cluster_holm_p"] == 0.20
    missing = be.classify(3.0, 0.01, 0.01, 0.2, 0.1, None, ok, cluster_holm_p=None, require_cluster=True)
    assert missing["outcome"] == "inconclusive"
    good = be.classify(3.0, 0.01, 0.01, 0.2, 0.1, None, ok, cluster_holm_p=0.01, require_cluster=True)
    assert good["outcome"] == "eligible_prospective"
    assert be.cluster_p(None) is None and abs(be.cluster_p(1.959964) - 0.025) < 1e-4


def test_primary_family_holm_on_cluster_p():
    fam = be.primary_family(
        {"B-1a": 0.01, "B-1b": 0.5}, {"B-1a": 0.01, "B-1b": 0.5}, {"B-1a": 0.02, "B-1b": 0.9}
    )
    assert abs(fam["holm_cluster"]["B-1a"] - 0.04) < 1e-12
    assert fam["holm_cluster"]["B-1b"] == 0.9


def test_monte_carlo_reports_all_three_rules():
    mc = b1_run.monte_carlo(7, 19, 1, workers=1)
    for world in ("null", "positive"):
        assert set(mc["rejection_rate"][world]) == {
            "analytic_only",
            "analytic_and_bootstrap_rev2",
            "analytic_bootstrap_cluster_rev3",
        }
        for v in mc["rejection_rate"][world].values():
            assert v["family_any"] >= max(v["B-1a"], v["B-1b"])
    assert len(mc["replications_detail"]) == 2


# ----------------------------------------------------------------------------- draft rev 3.1


def test_missing_p_keeps_the_family_size():
    # B-1b failed to produce a p: B-1a must still be corrected for a family of two
    fam = be.primary_family({"B-1a": 0.03, "B-1b": None}, {"B-1a": 0.03, "B-1b": float("nan")})
    assert fam["holm"]["B-1a"] == 0.06 and fam["holm"]["B-1b"] == 1.0
    assert fam["holm_bootstrap"]["B-1a"] == 0.06
    assert fam["missing"]["holm"] == ["B-1b"] and fam["missing"]["holm_bootstrap"] == ["B-1b"]
    full, missing = be.family_p({"x": 0.01, "y": None, "z": float("inf")}, ["x", "y", "z"])
    assert full == {"x": 0.01, "y": 1.0, "z": 1.0} and missing == ["y", "z"]


def test_robust_tost_uses_the_largest_se_and_refuses_missing_ones():
    small = be.tost_robust(0.0, {"nw": 0.005, "boot": 0.005, "issuer": 0.005}, 0.02, 59)
    assert small["equivalent"]
    big = be.tost_robust(0.0, {"nw": 0.005, "boot": 0.005, "issuer": 0.02}, 0.02, 59)
    assert not big["equivalent"] and big["se_source"] == "issuer"
    missing = be.tost_robust(0.0, {"nw": 0.005, "boot": None, "issuer": 0.005}, 0.02, 59)
    assert not missing["equivalent"] and missing["p"] is None
    # the outcome is then stop_insufficient, never stop_equivalent
    assert be.classify(0.2, 0.4, 0.4, 0.0, 0.1, missing, {})["outcome"] == "stop_insufficient"


def _ic_panel(seed, issuer_sd, n_dates=40, n_firms=200):
    rng = np.random.default_rng(seed)
    firm_sig = rng.normal(0, 1, n_firms)
    firm_lab = rng.normal(0, issuer_sd, n_firms)
    rows = []
    for t in range(n_dates):
        s = firm_sig + rng.normal(0, 0.5, n_firms) if issuer_sd else rng.normal(0, 1, n_firms)
        rows.append(
            pd.DataFrame(
                {
                    "date": pd.Timestamp("2017-01-31") + pd.offsets.MonthEnd(t),
                    "cik": np.arange(n_firms),
                    "s": s,
                    "label": firm_lab * firm_sig + rng.normal(0, 1, n_firms),
                    "p0": rng.uniform(-0.5, 0.5, n_firms),
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def test_twoway_ic_targets_the_mean_monthly_ic_and_sees_issuer_persistence():
    p = _ic_panel(1, 0.0)
    ic = be.partial_ic(p, "s", "label", ["p0"], [])
    tw = be.monthly_ic_twoway(p, "s", "label", ["p0"], [])
    assert abs(tw["mean"] - ic.mean()) < 1e-12 and tw["months"] == len(ic) and tw["df"] == len(ic) - 1
    # no issuer persistence: the two-way SE is close to the time-series SE
    assert 0.7 < tw["se_twoway"] / be.nw_test(ic, 0)["se"] < 1.3
    # a persistent issuer effect in the label that loads on a persistent signal (mean zero across
    # issuers): the time-series SE misses it, the issuer part does not
    q = _ic_panel(2, 0.3)
    ic_q = be.partial_ic(q, "s", "label", ["p0"], [])
    tw_q = be.monthly_ic_twoway(q, "s", "label", ["p0"], [])
    assert tw_q["se_issuer"] > 1.5 * be.nw_test(ic_q, 3)["se"]


def test_decide_uses_the_configured_b1a_issuer_test():
    cfg = b1_run.synthetic_cfg(b1_run.load_config())
    assert cfg["inference"]["b1a_issuer_test"] == "monthly_ic_twoway" and cfg["inference"]["robust_tost"]
    a = {
        "partial_ic": {"p": 0.001, "t": 3.5, "mean": 0.03, "se": 0.008},
        "bootstrap": {"p": 0.001},
        "issuer_cluster_t": 4.0,  # pooled diagnostic says yes
        "issuer_twoway": {"t": 0.5, "p": 0.31},  # the primary-estimand issuer test says no
        "tost": {"equivalent": False},
        "ic_by_year": {2017: 0.1},
    }
    b = {
        "regression": {"p": 0.9, "t": -1.0, "t_issuer": -1.0, "beta_x": -0.05, "se_dk": 0.04, "df": 20},
        "bootstrap": {"p": 0.9},
        "tost": {"equivalent": False},
        "yearly_feb_apr": {},
        "forecast": {},
    }
    d = b1_run.bp.decide(a, b, None, cfg)
    assert d["b1a_issuer_test"] == "monthly_ic_twoway" and d["B-1a"]["outcome"] == "inconclusive"
    cfg["inference"]["b1a_issuer_test"] = "pooled_regression"
    assert b1_run.bp.decide(a, b, None, cfg)["B-1a"]["outcome"] != "inconclusive"
    # missing secondary p-values stay in the BH family of three
    assert len(d["secondary_bh_q"]) == 3 and set(d["missing_p"]["secondary"]) == set(d["secondary_bh_q"])


def test_validation_knobs_default_to_the_original_worlds():
    f0, _ = bs.b1a_filings(5)
    f1, _ = bs.b1a_filings(5, issuer_signal_sd=0.0, industry_signal_sd=0.0)
    pd.testing.assert_frame_equal(f0, f1)
    g0, r0 = bs.b1b_world(5, "zero")
    g1, r1 = bs.b1b_world(5, "zero", firm_mean_sd=0.35, mkt_sd=0.06)
    pd.testing.assert_frame_equal(g0, g1)
    pd.testing.assert_frame_equal(r0, r1)
    f2, _ = bs.b1a_filings(5, issuer_signal_sd=0.1)
    assert not np.allclose(f0["cosine_nostop"].fillna(0), f2["cosine_nostop"].fillna(0))


def test_one_row_per_issuer_keeps_the_most_liquid_share_class():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2018-01-31"] * 4 + ["2018-02-28"] * 2),
            "cik": [1, 1, 2, 3, 1, 1],
            "symbol": ["GOOGL", "GOOG", "AAA", "BBB", "GOOGL", "GOOG"],
            "dollar_vol_63": [5.0, 9.0, 1.0, 1.0, np.nan, np.nan],
            "sim_rank": [0.1, 0.1, 0.2, -0.3, 0.4, 0.4],
        }
    )
    out, n = be.one_row_per_issuer(df)
    assert n == 2
    assert not out.duplicated(["date", "cik"]).any()
    jan = out[out["date"] == "2018-01-31"]
    assert jan.loc[jan["cik"] == 1, "symbol"].item() == "GOOG"  # more liquid
    feb = out[out["date"] == "2018-02-28"]
    assert feb["symbol"].item() == "GOOG"  # missing liquidity: symbol order
    assert list(out["symbol"])[:3] == ["GOOG", "AAA", "BBB"]  # original order kept
    same, n0 = be.one_row_per_issuer(df.drop_duplicates(["date", "cik"]))
    assert n0 == 0 and len(same) == 4


def test_corpus_built_on_other_facts_snapshot_is_a_problem():
    cfg = b1_run.load_config()
    inp = _fake_inputs()
    inp["identity"]["facts"] = {"snapshot_id": "20261219-bbbbbbbbbbbb", "id_matches_content": True}
    inp["corpus_manifest"] = {"facts_snapshot": "20261216-cccccccccccc"}
    chk = b1_run.checks(inp, cfg, require_bound=False)
    assert any("built with facts snapshot" in p for p in chk["problems"])
    inp["corpus_manifest"] = {"facts_snapshot": "20261219-bbbbbbbbbbbb"}
    chk = b1_run.checks(inp, cfg, require_bound=False)
    assert not any("built with facts snapshot" in p for p in chk["problems"])


def test_pin_writes_exact_ids_and_bindings_and_keeps_comments():
    text = UNPINNED.read_text()
    chk = {"ok": True, "problems": [], "b1a_signal_set_sha256": "a" * 64, "b1b_event_set_sha256": "b" * 64}
    chk.update({k: "c" * 64 for k in b1_run.PINNED_FILES})
    snaps = _unpinned_cfg()["snapshots"]
    rep = {
        "checks": chk,
        "snapshots": {**snaps, "text_corpus": "20261220-111111111111", "facts": "20261216-222222222222"},
    }
    rep["snapshots"] = {k: v.strip('"') for k, v in rep["snapshots"].items()}
    out = b1_run.pin_text(text, rep)
    import yaml

    cfg = yaml.safe_load(out)
    assert cfg["snapshots"]["text_corpus"] == "20261220-111111111111"
    assert cfg["snapshots"]["facts"] == "20261216-222222222222"
    assert cfg["snapshots"]["prices"] == snaps["prices"]
    assert cfg["binding"]["b1a_signal_set_sha256"] == "a" * 64
    assert "# exact id after the Mac corpus run" in out
    assert not rg.mutable_refs(cfg["snapshots"])
    with pytest.raises(SystemExit, match="problems"):
        b1_run.pin_text(text, {**rep, "checks": {**chk, "ok": False, "problems": ["x"]}})
    bad = {**rep, "snapshots": {**rep["snapshots"], "prices": "20261201-999999999999"}}
    with pytest.raises(SystemExit, match=r"snapshots\.prices"):
        b1_run.pin_text(text, bad)


def test_combined_filing_is_kept_once_under_the_member_company():
    orig = pd.DataFrame(
        {
            "cik": [1, 2, 2, 3, 3],
            "acc": ["A", "A", "B", "C", "C"],
            "filing_date": pd.to_datetime(["2020-02-01"] * 3 + ["2020-03-01"] * 2),
        }
    )
    cmap = pd.DataFrame(
        {
            "universe": ["sp500", "sp500", "sp500"],
            "cik": [1, 2, 3],
            "start": pd.to_datetime(["2010-01-01", "2019-01-01", "2010-01-01"]),
            "end": pd.to_datetime(["2017-12-31", None, None]),
        }
    )
    kept, dropped = bc.one_row_per_filing(orig, cmap)
    # A: company 2 is the member at filing, company 1 left the index in 2017; C: exact repeat
    assert sorted(map(tuple, kept[["cik", "acc"]].to_numpy().tolist())) == [(2, "A"), (2, "B"), (3, "C")]
    assert dropped.to_dict("records") == [{"cik": 1, "acc": "A", "kept_cik": 2, "decided_by": "membership"}]
    assert not kept["acc"].duplicated().any()


def _nonmember_pair(future_filings_for_2: int):
    """Two non-members file one combined document X on 2019-06-01. Before that date CIK 1 has two
    filings of its own and CIK 2 one; CIK 2 may have many more filings later."""
    rows = [(1, "p1", "2018-03-01"), (1, "p2", "2018-09-01"), (2, "q1", "2018-05-01")]
    rows += [(1, "X", "2019-06-01"), (2, "X", "2019-06-01")]
    rows += [(2, f"f{i}", f"2020-{1 + i % 12:02d}-15") for i in range(future_filings_for_2)]
    orig = pd.DataFrame(rows, columns=["cik", "acc", "filing_date"])
    orig["filing_date"] = pd.to_datetime(orig["filing_date"])
    cmap = pd.DataFrame(
        {"universe": ["sp500"], "cik": [99], "start": pd.to_datetime(["2010-01-01"]), "end": [pd.NaT]}
    )
    return orig, cmap


def test_adding_future_filings_cannot_change_a_historical_combined_filing_assignment():
    base = None
    for n in (0, 1, 5, 40):
        orig, cmap = _nonmember_pair(n)
        kept, dropped = bc.one_row_per_filing(orig, cmap)
        held = kept.set_index("acc").loc["X", "cik"]
        assert held == 1  # more filings before the date
        assert dropped.to_dict("records") == [
            {"cik": 2, "acc": "X", "kept_cik": 1, "decided_by": "prior_filings"}
        ]
        base = base or held
        assert held == base
    # the superseded whole-window count would have flipped it once CIK 2 files enough later
    import b1_combined_check as cc

    orig, cmap = _nonmember_pair(40)
    assert cc.full_window_choice(orig, cmap)["X"] == 2


def test_combined_filing_ties_fall_to_the_lower_cik():
    orig = pd.DataFrame(
        {"cik": [5, 3], "acc": ["Y", "Y"], "filing_date": pd.to_datetime(["2019-01-02", "2019-01-02"])}
    )
    cmap = pd.DataFrame(
        {"universe": ["sp500"], "cik": [99], "start": pd.to_datetime(["2010-01-01"]), "end": [pd.NaT]}
    )
    kept, dropped = bc.one_row_per_filing(orig, cmap)
    assert kept["cik"].tolist() == [3]
    assert dropped["decided_by"].tolist() == ["lower_cik"]


def test_combined_check_reports_tiers_and_whether_the_corpus_needs_a_rebuild():
    import b1_combined_check as cc

    orig, cmap = _nonmember_pair(40)
    filings = orig.rename(columns={"acc": "accession"}).assign(is_amendment=False, doc_sha256="h")
    # a corpus built by the superseded rule holds X under CIK 2
    feats_old = pd.DataFrame({"accession": ["X"], "cik": [2]})
    rep = cc.check(filings, feats_old, cmap)
    assert rep["combined_filings"] == 1 and rep["rows_dropped"] == 1
    assert rep["decided_by_point_in_time_rule"] == {"prior_filings": 1}
    assert rep["decided_by_superseded_rule"] == {"full_window_count": 1}
    assert rep["assignments_changed_by_point_in_time_rule"] == 1
    assert rep["rebuild_needed"] is True
    rep = cc.check(filings, pd.DataFrame({"accession": ["X"], "cik": [1]}), cmap)
    assert rep["rebuild_needed"] is False


def test_filing_table_refuses_a_repeated_accession():
    meta = pd.DataFrame({"cik": [1, 2], "accession": ["A", "A"]})
    pairs = pd.DataFrame({"reason": [], "section": [], "base_form": []})
    with pytest.raises(ValueError, match="one row per accession"):
        bc.filing_table(meta, pairs, pd.Series(dtype=float))


def test_vol_targets_with_no_events_returns_an_empty_frame():
    idx = pd.bdate_range("2020-01-01", periods=100)
    R = pd.DataFrame({1: np.zeros(100)}, index=idx)
    ev = pd.DataFrame({"accession": [], "cik": [], "origin": []})
    v = be.vol_targets(R, ev, 63, idx[-1], read_outcomes=False)
    assert len(v) == 0 and "eligible" in v.columns


def test_repo_config_is_pinned_to_exact_ids_and_hashes():
    cfg = b1_run.load_config()
    assert not rg.mutable_refs(cfg["snapshots"])
    assert all(v for v in cfg["binding"].values())
    for k, f in b1_run.PINNED_FILES.items():
        assert cfg["binding"][k] == rg.file_sha256(ROOT / f)


def _real_shaped_inputs(seed: int = 7):
    """Panel and events built the way ``b1_run.real_inputs`` builds them on the Mac: every signal
    column from :func:`b1_run.b1a_signal_panel` (an outer merge), left-merged onto a universe
    panel that has firms with no usable filing, with the production column names. No real data."""
    cfg = b1_run.load_config()
    rng = np.random.default_rng(seed)
    f, dates = bs.b1a_filings(seed, n_firms=200)
    tenk = f["base_form"] == "10-K"
    f["sim"] = f["cosine_nostop"]
    for col in ("sim_raw_tf", "sim_tfidf", "full_cosine_nostop", "mdna_cosine_nostop", "sim_v2"):
        f[col] = np.clip(f["sim"] + rng.normal(0, 0.05, len(f)), 0.01, 0.999)
    for col in ("risk_factors_cosine_nostop", "rf_new_share"):
        f[col] = np.where(tenk & ~f["is_amendment"], rng.beta(2, 8, len(f)), np.nan)
    f["fiscal_change"] = rng.random(len(f)) < 0.02
    sig = b1_run.b1a_signal_panel(f, dates[:-1], cfg)
    uni = bs.b1a_returns(seed, sig.rename(columns={"sim_rank": "signal"}), 0.0, n_firms=230)
    uni = uni.drop(columns=["signal"]).rename(
        columns={
            **{f"p{k}": c for k, c in enumerate(cfg["b1a"]["price_controls"])},
            **{f"f{k}": c for k, c in enumerate(cfg["b1a"]["fundamental_controls"])},
        }
    )
    uni["financial"] = uni["cik"] % 7 == 0
    uni["division"] = np.where(uni["cik"] % 3 == 0, "D", "E")
    panel = uni.merge(sig, on=["date", "cik"], how="left")
    panel["fiscal_change"] = panel["sim_rank_accession"].map(f.set_index("accession")["fiscal_change"])
    ff, R = bs.b1b_world(seed + 100, "null")
    ff["rf_new_share"] = ff["new_share"]
    for col in (
        "rf_removed_share",
        "rf_jaccard_distance",
        "rf_new_share_no_boilerplate_removal",
        "rf_new_share_v2",
    ):
        ff[col] = np.clip(ff["new_share"] + rng.normal(0, 0.05, len(ff)), 0, 1)
    ff["fiscal_change"] = False
    ev = b1_run.b1b_event_frame(ff, cfg)
    ev = ev[ev["origin"] >= pd.Timestamp(cfg["discovery"]["start"])]
    events = be.vol_targets(R, ev, cfg["b1b"]["horizon"], R.index[-1])
    return cfg, panel, events


def test_real_shaped_panel_runs_through_the_whole_real_body():
    """B-1 attempt 1 failed on the Mac: firms in the universe with no usable filing carry a
    missing ``fresh`` flag after the left merge, and the fresh-filings sensitivity masked with it.
    Synthetic mode never built that shape. This runs every step of ``run_real`` after the inputs
    on a panel with the production shape and column names."""
    from pts.text import b1_pipeline as bp

    cfg, panel, events = _real_shaped_inputs()
    assert panel["fresh"].isna().any()  # the shape that broke attempt 1
    a = bp.run_b1a(panel, cfg, draws=40)
    b = bp.run_b1b(events, cfg, draws=40)
    r = bp.run_b1b_return(panel, cfg)
    for name in ("raw_tf", "tfidf_pit", "full_document", "mdna_only", "risk_factors_only", "parser_v2"):
        assert a["sensitivities"][name].get("n", 0) > 2 or "t" in a["sensitivities"][name]
    for name in ("fresh_filings_only", "no_fiscal_change", "non_financial_complete_case", "sector_neutral"):
        assert name in a["sensitivities"]
    assert r["months"] > 0
    dec = bp.decide(a, b, r, cfg)
    assert {"B-1a", "B-1b"} <= set(dec)
    json.dumps({"b1a": a, "b1b": b, "b1b_return": r, "decision": dec}, default=b1_run._json_default)


def test_fresh_filings_sensitivity_counts_a_missing_flag_as_not_fresh():
    from pts.text import b1_pipeline as bp

    cfg, panel, _events = _real_shaped_inputs()
    fresh = panel["fresh"].fillna(False).astype(bool)
    want = be.partial_ic(
        be.one_row_per_issuer(panel)[0].loc[lambda p: p["fresh"].fillna(False).astype(bool)],
        cfg["b1a"]["signal"],
        "label",
        cfg["b1a"]["price_controls"],
        cfg["b1a"]["fundamental_controls"],
        cfg["b1a"]["min_names"],
    )
    got = bp.run_b1a(panel, cfg, draws=20)["sensitivities"]["fresh_filings_only"]
    assert fresh.sum() < len(panel)
    assert got["n"] == len(want)
