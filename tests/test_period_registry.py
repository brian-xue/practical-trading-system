from pts import period_registry as pr


def _row(tid, hyp, strat, start, end, purpose="research", dataset=None, logged="2026-12-16T00:00:00Z", **kw):
    cfg = {"strategy": {"name": strat, "params": kw.pop("params", {})}}
    if dataset is not None:
        cfg["membership_universe"] = {"dataset": dataset}
    else:
        cfg["universe"] = ["SPY", "TLT"]
    r = {
        "trial_id": tid,
        "hypothesis": hyp,
        "purpose": purpose,
        "config": cfg,
        "window": {"start": start, "end": end},
        "logged_at": logged,
        "data_snapshot": "snap",
    }
    r.update(kw)
    return r


def test_blocks_and_kinds():
    rows = [
        _row("H-2-0001", "H-2", "cross_section_momentum", "2017-01-31", "2026-08-18", dataset="membership"),
        _row(
            "X-0001",
            "X",
            "cross_section_momentum",
            "2022-01-31",
            "2026-12-11",
            purpose="exploratory_reuse",
            dataset="membership",
            logged="2026-12-17T00:00:00Z",
        ),
    ]
    reg = pr.build(rows, generated_at="t")
    u = reg["families"]["price_momentum"]["universes"]["sp500"]
    assert set(u["blocks"]) == {"2017_2021", "2022_2026"}
    b = u["blocks"]["2022_2026"]
    assert b["accesses"] == 2 and b["by_kind"] == {"discovery": 1, "reuse": 1}
    assert b["runs"][1]["prior_accesses_in_cell"] == 1
    assert u["locked_block_seen_before_lock"] is True
    assert [x["block"] for x in u["untouched_blocks"]] == ["pre_2012", "2012_2016", "forward_2027"]
    # momentum literature sample ends ~2011, so 2012-2016 is post-publication
    assert u["untouched_blocks"][1]["after_literature_sample"] is True
    assert u["untouched_blocks"][0]["after_literature_sample"] is False


def test_composite_maps_to_two_families_and_locked_kind():
    rows = [
        _row(
            "A-3-0013",
            "A-3",
            "fundamental_score",
            "2022-01-31",
            "2026-12-11",
            purpose="locked_validation",
            dataset="membership",
            locked={"prereg_file": "docs/prereg/A3_CONFIRMATION.md", "prereg_sha256": "abc"},
        )
    ]
    reg = pr.build(rows, generated_at="t")
    for fam in ("profitability", "net_issuance"):
        u = reg["families"][fam]["universes"]["sp500"]
        assert u["blocks"]["2022_2026"]["by_kind"] == {"project_locked_validation": 1}
        assert u["locked_block_used"] is True
        assert u["blocks"]["2022_2026"]["runs"][0]["prereg_sha256"] == "abc"


def test_residual_features_add_family_and_fixed_universe():
    rows = [
        _row(
            "E-2-0002",
            "E-2",
            "ml_rank",
            "2022-01-31",
            "2026-12-11",
            dataset="membership_iwm",
            params={"features": ["mom_12_1", "res_5d"]},
        ),
        _row("H-1-0001", "H-1", "trend_vol_target", "2007-03-30", "2016-12-30"),
    ]
    reg = pr.build(rows, generated_at="t")
    assert "r2000" in reg["families"]["residual_reversal"]["universes"]
    assert "r2000" in reg["families"]["price_feature_ml"]["universes"]
    etf = reg["families"]["trend_and_vol_targeting"]["universes"]["fixed:SPY,TLT"]
    assert set(etf["blocks"]) == {"pre_2012", "2012_2016"}
    assert pr.summary_lines(reg)


def test_unmapped_strategy_is_visible():
    reg = pr.build([_row("Z-1", "Z", "mystery", "2018-01-01", "2019-01-01", dataset="membership")], "t")
    assert "unmapped:mystery" in reg["families"]


def test_require_unseen_refuses_seen_cells():
    import pytest

    rows = [_row("H-4-0001", "H-4", "earnings_drift", "2017-02-03", "2026-08-18", dataset="membership")]
    with pytest.raises(pr.PeriodAlreadySeen):
        pr.require_unseen(rows, "earnings_surprise", "sp500", "2017_2021")
    pr.require_unseen(rows, "earnings_surprise", "sp500", "2012_2016")
    pr.require_unseen(rows, "earnings_surprise", "r2000", "2017_2021")


def test_stock_2008_2016_is_infeasible_and_marked():
    import pytest

    assert pr.eligibility("sp500", "2012_2016")["status"] == "infeasible_free_data"
    assert pr.eligibility("r2000", "pre_2012")["return_experiments"] is False
    assert pr.eligibility("fixed:SPY,TLT", "2012_2016")["return_experiments"] is True
    assert pr.eligibility("sp500", "forward_2027")["confirmation"] is True
    with pytest.raises(pr.PeriodIneligible):
        pr.require_eligible("sp500", "2012_2016")
    pr.require_eligible("sp500", "2017_2021")
    rows = [
        _row("H-2-0001", "H-2", "cross_section_momentum", "2017-01-31", "2021-12-31", dataset="membership")
    ]
    reg = pr.build(rows, generated_at="t")
    u = reg["families"]["price_momentum"]["universes"]["sp500"]
    st = {x["block"]: x["eligibility"] for x in u["untouched_blocks"]}
    assert st["2012_2016"] == "infeasible_free_data" and st["2022_2026"] == "locked_validation"
    assert u["untouched_and_eligible_for_replication"] == ["2022_2026"]
    assert reg["block_eligibility"]["stock_universes"]["pre_2012"]["status"] == "infeasible_free_data"


def test_text_families_and_text_input_policy():
    from pts import period_registry as pr

    assert pr.FAMILY_OF_HYPOTHESIS["B1"] == ["disclosure_similarity", "risk_factor_change"]
    for fam in pr.FAMILY_OF_HYPOTHESIS["B1"]:
        assert fam in pr.LITERATURE
    assert pr.TEXT_INPUT_POLICY["outcome_blocks"] == ["2017_2021"]
    # text available from 2008 never makes the 2008-2016 stock panel eligible
    assert pr.eligibility("sp500", "2012_2016")["return_experiments"] is False
