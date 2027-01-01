"""Broker-reading card: recovery of a known move, sizing rule, refusals. Invented stock ZZZ only."""

from __future__ import annotations

import copy
import importlib.util
import math
import tomllib
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from pts.research.options_info import hand_card as hc
from pts.research.options_info import sizing_rule as rule
from pts.research.options_info.chain import trading_days
from pts.research.options_info.events import DAY, NORMAL_ABS
from pts.research.options_info.pricing import black

_spec = importlib.util.spec_from_file_location(
    "p7_earnings_card", Path(__file__).parents[1] / "scripts/p7_earnings_card.py"
)
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

SETTINGS = {
    "account_value": 100_000,
    "loss_budget_pct": 1.0,
    "typical_move_pct": 4.0,
    "interest_rate_pct": 4.0,
}


def leg(session, expiry, strike=100.0, spot=100.0, o=0.015, j=0.075, half=0.01, rate=0.04):
    n = trading_days(session, expiry, hc.HOLIDAYS)
    yrs = (expiry - session).days / 365
    F, D, T = spot * math.exp(rate * yrs), math.exp(-rate * yrs), n * DAY
    v = math.sqrt(((n - 1) * o * o + j * j) / T)
    out = {"date": expiry, "strike": strike, "quote_time": "15:49"}
    for side, cp in (("call", 1), ("put", -1)):
        m = black(F, strike, T, v, D, cp)
        out[f"{side}_bid"], out[f"{side}_ask"] = m * (1 - half), m * (1 + half)
    return out


def card(session=date(2027, 2, 3), e1=date(2027, 2, 5), e2=date(2027, 2, 12), **kw):
    legkw = {k: kw.pop(k) for k in ("o", "j", "half", "strike") if k in kw}
    return {
        "symbol": "ZZZ", "read_at": f"{session} 15:50", "report_date": "2027-02-03", "report_when": "after",
        "date_confirmed": True, "share_price": 100.0, "shares_held": 120,
        "past_moves_pct": [3, -5, 4, 6, -2, 4, 5, -3],
        "expiry_1": leg(session, e1, **legkw), "expiry_2": leg(session, e2, **legkw), **kw,
    }  # fmt: skip


def test_recovers_known_move_and_size():
    r = hc.evaluate(card(), SETTINGS)
    assert r.implied_abs == pytest.approx(NORMAL_ABS * 0.075, rel=1e-6)
    assert r.past_abs == pytest.approx(0.04)  # mean 4.0%, typical 4.0%
    sd = math.sqrt(r.implied_abs * r.past_abs) * math.sqrt(2)
    assert r.sd == pytest.approx(sd)
    assert r.shares == math.floor(1000 / (1.65 * sd) / 100)
    assert r.basis == "blend" and r.kind == "weekly" and r.notes == ()
    assert r.shares_low <= r.shares <= r.shares_high
    assert r.loss_at_held == pytest.approx(1.65 * sd * 0.12)


def test_document_example():
    """Doc 04 use 1: average move 6.0% gives SD 8.5%; 6.8% blended SD allows 8.9% of the account."""
    assert 0.06 / hc.T4_ABS == pytest.approx(0.085, abs=5e-4)
    assert 0.01 / (hc.TAIL * 0.068) == pytest.approx(0.089, abs=5e-4)


def test_t4_ratio_by_quadrature():
    x = np.linspace(-400, 400, 4_000_001)
    f = 0.375 * (1 + x * x / 4) ** -2.5
    w = x[1] - x[0]
    assert (np.abs(x) * f).sum() * w / math.sqrt(2.0) == pytest.approx(hc.T4_ABS, abs=1e-3)


@pytest.mark.parametrize("strike", [97.5, 100.0, 102.5])
def test_strike_off_the_money(strike):
    assert hc.evaluate(card(strike=strike), SETTINGS).implied_abs == pytest.approx(
        NORMAL_ABS * 0.075, rel=1e-4
    )


def test_before_open_reading_the_day_before():
    c = card(session=date(2027, 2, 2), report_when="before")
    r = hc.evaluate(c, SETTINGS)
    assert r.notes == () and r.implied_abs == pytest.approx(NORMAL_ABS * 0.075, rel=1e-6)


def test_friday_after_close_uses_next_week_and_skips_holiday():
    # Friday 12 Feb after the close; Monday 15 Feb is a holiday, so the reaction is on Tuesday
    c = card(session=date(2027, 2, 12), e1=date(2027, 2, 19), e2=date(2027, 2, 26), report_date="2027-02-12")
    assert hc.evaluate(c, SETTINGS).notes == ()
    c["expiry_1"] = leg(date(2027, 2, 12), date(2027, 2, 12 + 4))
    assert hc.evaluate(c, SETTINGS).notes == ()  # expires on the reaction day itself
    c["expiry_1"]["date"] = date(2027, 2, 12)
    with pytest.raises(hc.CardError, match="before the stock can react"):
        hc.evaluate(c, SETTINGS)


@pytest.mark.parametrize(
    "when,read",
    [("after", "2027-02-04 09:45"), ("before", "2027-02-03 09:45"), ("before", "2027-02-04 10:00")],
)
def test_reading_after_the_report_is_refused(when, read):
    with pytest.raises(hc.CardError, match="after the report"):
        hc.evaluate(card(report_when=when, read_at=read), SETTINGS)


@pytest.mark.parametrize("read", ["2027-02-03 16:00", "2027-02-03 09:00", "2027-01-30 12:00",
                                  "2027-01-18 12:00", "3:50pm", ""])  # fmt: skip
def test_reading_outside_market_hours_is_refused(read):
    with pytest.raises(hc.CardError, match="read_at"):
        hc.evaluate(card(read_at=read), SETTINGS)


def test_early_close():
    c = card(session=date(2027, 11, 26), read_at="2027-11-26 13:30", report_date="2027-11-26",
             e1=date(2027, 12, 3), e2=date(2027, 12, 10))  # fmt: skip
    with pytest.raises(hc.CardError, match="13:00"):
        hc.evaluate(c, SETTINGS)
    assert hc.evaluate({**c, "read_at": "2027-11-26 12:45"}, SETTINGS).shares > 0


def test_early_reading_and_unconfirmed_date_are_noted():
    c = card(session=date(2027, 2, 1), date_confirmed=False)
    notes = " ".join(hc.evaluate(c, SETTINGS).notes)
    assert "2 trading day(s)" in notes and "not confirmed" in notes


def test_monthly_names_get_a_range():
    r = hc.evaluate(card(e1=date(2027, 2, 19), e2=date(2027, 3, 19)), SETTINGS)
    assert r.kind == "monthly" and r.shares_low < r.shares < r.shares_high
    assert r.shares_high / r.shares_low > 1.15
    assert " to " in hc.verdict(r) and "range" in hc.render(r)
    mid = hc.evaluate({**card(e1=date(2027, 2, 19), e2=date(2027, 3, 19)), "shares_held": r.shares}, SETTINGS)
    assert hc.verdict(mid).startswith("Unclear")


def test_second_event_before_first_expiry_gives_no_size():
    r = hc.evaluate(card(other_event_date="2027-02-05", other_event_name="Court ruling"), SETTINGS)
    assert r.shares is None and r.basis == "none" and "No size" in hc.render(r)
    r = hc.evaluate(card(other_event_date="2027-02-10"), SETTINGS)
    assert r.shares is not None and "comes between the expiries" in " ".join(r.notes)
    assert hc.evaluate(card(other_event_date="2027-02-20"), SETTINGS).notes == ()


def test_wide_or_missing_bid_falls_back_to_past_moves():
    for key, value in (("call_bid", 0.5), ("put_bid", 0)):
        c = card()
        c["expiry_1"][key] = value
        r = hc.evaluate(c, SETTINGS)
        assert r.shares_if_move_larger is None
        assert r.basis == "past_only" and math.isnan(r.implied_abs)
        assert r.shares == r.shares_past_only and "not usable" in " ".join(r.notes)


def test_no_event_hump_falls_back():
    r = hc.evaluate(card(j=0.015), SETTINGS)
    assert r.basis == "past_only" and "no clear earnings move" in " ".join(r.notes)


def test_typing_errors_are_caught():
    c = card()
    c["expiry_1"]["call_bid"], c["expiry_1"]["call_ask"] = 4.9, 5.0  # was about 3
    assert "Recheck the numbers" in " ".join(hc.evaluate(c, SETTINGS).notes)
    c = card()
    c["expiry_1"]["put_bid"], c["expiry_1"]["put_ask"] = 3.3, 3.1
    with pytest.raises(hc.CardError, match="above the ask"):
        hc.evaluate(c, SETTINGS)


@pytest.mark.parametrize(
    "change,match",
    [
        ({"shares_hold": 5}, "unknown entry"),
        ({"share_price": ""}, "share_price"),
        ({"share_price": 140.0}, "more than 5%"),
        ({"report_when": "evening"}, "report_when"),
        ({"report_date": "2027-02-06"}, "not a trading day"),
        ({"report_date": "2031-02-06"}, "calendar"),
        ({"past_moves_pct": [400]}, "typing error"),
        ({"past_moves_pct": "4, 5"}, "list of numbers"),
        ({"symbol": ""}, "symbol"),
        ({"expiry_2": None}, "missing"),
    ],
)
def test_bad_cards(change, match):
    with pytest.raises(hc.CardError, match=match):
        hc.evaluate({**card(), **change}, SETTINGS)


def test_second_expiry_too_close():
    with pytest.raises(hc.CardError, match="week"):
        hc.evaluate(card(e2=date(2027, 2, 8)), SETTINGS)


@pytest.mark.parametrize("key", ["account_value", "loss_budget_pct"])
def test_cap_and_account_have_no_default(key):
    with pytest.raises(hc.CardError, match=key):
        hc.evaluate(card(), {**SETTINGS, key: ""})


def test_past_moves_shrink_and_gaps():
    s = {**SETTINGS, "typical_move_pct": 8.0}
    eight = hc.evaluate(card(), s).past_abs
    assert eight == pytest.approx(math.sqrt(0.04 * 0.08))
    four = hc.evaluate(card(past_moves_pct=[4, 4, 4, 4]), s).past_abs
    assert eight < four < 0.08
    r = hc.evaluate(card(past_moves_pct=[]), s)
    assert r.basis == "options_only" and r.shares_past_only is None and r.shares > 0
    hc.render(r)
    assert hc.evaluate(card(), {**SETTINGS, "typical_move_pct": ""}).past_abs == pytest.approx(0.04)


def test_small_position_needs_nothing_and_never_suggests_buying():
    text = hc.render(hc.evaluate(card(shares_held=20), SETTINGS))
    assert "Nothing to change" in text and "limit is" not in text
    assert "more than your loss budget plans for" in hc.render(hc.evaluate(card(shares_held=200), SETTINGS))


def test_command_line_round_trip(tmp_path, capsys):
    assert cli.main(["--new", "zzz", "--folder", str(tmp_path)]) == 0
    assert cli.main(["--new", "ZZZ", "--folder", str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ZZZ.toml", "ZZZ_2.toml", "settings.toml"]
    blank = tomllib.loads((tmp_path / "ZZZ.toml").read_text())
    assert set(blank) <= hc.CARD_KEYS
    assert cli.main(["--new", "YYY", "--advanced", "--folder", str(tmp_path)]) == 0
    wide = tomllib.loads((tmp_path / "YYY.toml").read_text())
    assert set(wide) <= hc.CARD_KEYS and wide["expiry_1"]["strikes"] == [] and "recheck" in wide
    (tmp_path / "YYY.toml").unlink()
    assert cli.main(["ZZZ.toml", "--folder", str(tmp_path)]) == 1
    assert "account_value" in capsys.readouterr().err
    (tmp_path / "settings.toml").write_text("\n".join(f"{k} = {v}" for k, v in SETTINGS.items()))
    c = copy.deepcopy(card())
    lines = [f"{k} = {v!r}".replace("True", "true") for k, v in c.items() if not isinstance(v, dict)]
    for name in ("expiry_1", "expiry_2"):
        lines += [
            f"[{name}]",
            *(f"{k} = {v!r}" if isinstance(v, str) else f"{k} = {v}" for k, v in c[name].items()),
        ]
    (tmp_path / "ZZZ.toml").write_text("\n".join(lines))
    assert cli.main(["ZZZ.toml", "--folder", str(tmp_path)]) == 0
    assert "ZZZ" in capsys.readouterr().out
    assert cli.main(["nope.toml", "--folder", str(tmp_path)]) == 1


def test_guide_example_matches_the_code():
    text = (Path(__file__).parents[1] / "docs/phase7/07_BROKER_READING_GUIDE.md").read_text()
    blocks = {b.split("\n", 1)[0]: b.split("\n", 1)[1] for b in text.split("```")[1::2]}
    example = hc.evaluate(tomllib.loads(blocks["toml"]), SETTINGS)
    assert blocks["text"].strip() == hc.render(example)


def test_default_folder_is_ignored_by_git():
    assert "/data/" in (Path(__file__).parents[1] / ".gitignore").read_text().splitlines()


def test_fractional_shares_and_large_cap():
    r = hc.evaluate(card(shares_held=12.5), SETTINGS)
    assert r.shares_held == 12.5 and "12.5 shares" in hc.render(r)
    big = hc.evaluate(card(), {**SETTINGS, "loss_budget_pct": 20})
    assert big.max_weight == 1.0 and big.shares == 1000


def test_noisy_quotes_are_noted():
    c = card(half=0.11, e1=date(2027, 2, 19), e2=date(2027, 2, 26))
    assert "rough" in " ".join(hc.evaluate(c, SETTINGS).notes)


def test_cent_rounded_prices_stay_close():
    """Two-decimal prices, as typed from a screen, move the implied figure by little."""
    c = card()
    for name in ("expiry_1", "expiry_2"):
        c[name] = {k: round(v, 2) if k[-3:] in ("bid", "ask") else v for k, v in c[name].items()}
    assert hc.evaluate(c, SETTINGS).implied_abs == pytest.approx(NORMAL_ABS * 0.075, rel=0.01)


# ---------------------------------------------------------------- review of 2027-01-01: reliability
SESSION, E1, E2 = date(2027, 2, 3), date(2027, 2, 5), date(2027, 2, 12)
KS = (95.0, 97.5, 100.0, 102.5, 105.0)


def wide(ks=KS, **kw):
    """Advanced card: several strikes per expiry, cent prices."""
    c = card(**kw)
    for name, e in (("expiry_1", E1), ("expiry_2", E2)):
        rows = []
        for k in ks:
            x = leg(SESSION, e, strike=k)
            rows.append([k, *(round(x[q], 2) for q in hc.QUOTES)])
        c[name] = {"date": e, "quote_time": "15:49", "strikes": rows}
    return c


def scale(c, f, expiries=("expiry_1", "expiry_2"), only=None):
    c = copy.deepcopy(c)
    for name in expiries:
        for row in c[name]["strikes"]:
            if only is None or row[0] in only:
                row[1:] = [round(x * f, 2) for x in row[1:]]
    return c


def test_advanced_card_agrees_with_simple_and_says_what_it_checked():
    r, s = hc.evaluate(wide(), SETTINGS), hc.evaluate(card(), SETTINGS)
    assert r.mode == "advanced" and s.mode == "simple" and r.notes == ()
    assert r.implied_abs == pytest.approx(s.implied_abs, rel=0.01)
    assert "strikes agree with each other" in r.checks and "strikes agree" not in " ".join(s.checks)
    assert "One strike can't show" in hc.render(s) and "One strike can't show" not in hc.render(r)
    two = wide(ks=(97.5, 100.0))
    assert hc.evaluate(two, SETTINGS).mode == "simple"


def test_both_legs_low_pass_parity_in_simple_mode():
    """The adversarial case of the review: nothing computed from one strike can see this."""
    c = card()
    for name in ("expiry_1", "expiry_2"):
        for q in hc.QUOTES:
            c[name][q] *= 0.7
        del c[name]["quote_time"]
    r = hc.evaluate(c, SETTINGS)
    assert r.basis == "blend" and r.implied_abs < 0.72 * NORMAL_ABS * 0.075
    assert "call and put fit the share price" in r.checks  # parity passes, and that proves little
    assert r.quote_age == "unknown" and "can't be ruled out" in " ".join(r.notes)
    assert r.shares_if_move_larger < r.shares


def test_whole_chain_old_passes_every_strike_check_too():
    """Several strikes don't help when all are old alike; only a clock or a second look does."""
    c = wide()
    for name, e in (("expiry_1", E1), ("expiry_2", E2)):
        c[name]["strikes"] = [
            [k, *(round(leg(SESSION, e, strike=k, j=0.05)[q], 2) for q in hc.QUOTES)] for k in KS
        ]
        del c[name]["quote_time"]
    r = hc.evaluate(c, SETTINGS)
    assert r.basis == "blend" and "strikes agree with each other" in r.checks
    assert r.quote_age == "unknown"
    row = c["expiry_1"]["strikes"][2]
    c["recheck"] = {"read_at": "2027-02-03 15:58", "share_price": 100.6,
                    **dict(zip(hc.QUOTES, row[1:], strict=True))}  # fmt: skip
    r = hc.evaluate(c, SETTINGS)
    assert r.quote_age == "old" and r.basis == "past_only" and r.shares == r.shares_past_only


@pytest.mark.parametrize("only", [(100.0,), (97.5,), (102.5,)])
@pytest.mark.parametrize("f", [0.7, 1.35])
def test_one_strike_with_both_legs_wrong_is_caught_in_advanced_mode(only, f):
    r = hc.evaluate(scale(wide(), f, ("expiry_1",), only), SETTINGS)
    assert r.basis == "past_only" and "strikes don't fit together" in " ".join(r.notes)


def test_one_wrong_leg_is_caught_by_the_other_strikes():
    c = wide()
    c["expiry_1"]["strikes"][2][1:3] = [x + 0.5 for x in c["expiry_1"]["strikes"][2][1:3]]
    assert "don't fit together" in " ".join(hc.evaluate(c, SETTINGS).notes)


def test_each_strike_check_fires_alone():
    from pts.research.options_info.surface import build_slice

    def problems(change):
        c = wide()
        change(c["expiry_1"]["strikes"])
        _, q, _ = hc._leg_rows(c, "expiry_1", "ZZZ", hc._market_time(c["read_at"], "read_at"), 100.0)
        s = build_slice(q, 2 * DAY, 1.0, carry_forward=100.0)
        return " ".join(hc.strike_problems(q, s, 1.0, 100.0))

    assert problems(lambda r: None) == ""
    assert "dearer" in problems(lambda r: r[3].__setitem__(slice(1, 3), [3.6, 3.7]))
    assert "distance" in problems(lambda r: r[1].__setitem__(slice(1, 3), [6.1, 6.2]))
    assert "neighbours allow" in problems(lambda r: r[2].__setitem__(slice(1, 3), [3.8, 3.9]))


@pytest.mark.parametrize("quote,age", [("15:49", "checked"), ("15:50:30", "checked"), ("15:36", "checked"),
                                       ("15:30", "old"), ("15:55", "old"), ("2027-02-02 15:59", "old"),
                                       ("", "unknown")])  # fmt: skip
def test_quote_time_is_separate_from_reading_time(quote, age):
    c = card()
    c["expiry_1"]["quote_time"] = quote
    r = hc.evaluate(c, SETTINGS)
    assert r.quote_age == age
    assert r.basis == ("past_only" if age == "old" else "blend")
    assert ("minutes old" in " ".join(r.checks)) == (age == "checked")


def test_bad_quote_time_is_refused():
    c = card()
    c["expiry_1"]["quote_time"] = "ten to four"
    with pytest.raises(hc.CardError, match="quote_time"):
        hc.evaluate(c, SETTINGS)


def test_second_reading_outcomes():
    c = card()
    q = {k: c["expiry_1"][k] for k in hc.QUOTES}
    c["recheck"] = {"read_at": "2027-02-03 15:57", "share_price": 100.05, **q}
    assert "proves little" in " ".join(hc.evaluate(c, SETTINGS).notes)
    c["recheck"] = {
        "read_at": "2027-02-03 15:57",
        "share_price": 100.4,
        **{k: v * 1.02 for k, v in q.items()},
    }
    assert "option prices moved between two readings" in hc.evaluate(c, SETTINGS).checks
    c["recheck"] = {"read_at": "2027-02-03 15:57", "share_price": 100.0, **{k: v * 1.2 for k, v in q.items()}}
    assert "Use the later one" in " ".join(hc.evaluate(c, SETTINGS).notes)
    c["recheck"]["read_at"] = "2027-02-03 15:40"
    with pytest.raises(hc.CardError, match="1 to 60 minutes"):
        hc.evaluate(c, SETTINGS)
    c["recheck"] = dict.fromkeys(hc.RECHECK_KEYS, "")
    assert hc.evaluate(c, SETTINGS).notes == ()


def test_share_price_gap_asks_then_refuses():
    small, large = card(), card()
    for c, up in ((small, 0.5), (large, 1.5)):
        for k in ("call_bid", "call_ask"):
            c["expiry_1"][k] += up
    r = hc.evaluate(small, SETTINGS)
    assert (
        r.basis == "blend"
        and "same minute" in " ".join(r.notes)
        and "fit the share" not in " ".join(r.checks)
    )
    assert hc.evaluate(large, SETTINGS).basis == "past_only"


def test_dividend_between_now_and_expiry():
    """Options priced on a share that drops $1.50 ex-dividend: wrong without the entry, right with it."""
    c = card()
    c["expiry_2"] = leg(SESSION, E2, spot=98.5)
    assert hc.evaluate(c, SETTINGS).basis == "past_only"
    c |= {"dividend_date": "2027-02-09", "dividend_amount": 1.5}
    r = hc.evaluate(c, SETTINGS)
    assert r.basis == "blend" and r.notes == ()
    assert r.implied_abs == pytest.approx(NORMAL_ABS * 0.075, rel=0.01)
    with pytest.raises(hc.CardError, match="dividend_amount"):
        hc.evaluate({**c, "dividend_amount": ""}, SETTINGS)
    with pytest.raises(hc.CardError, match="looks wrong"):
        hc.evaluate({**c, "dividend_amount": 15}, SETTINGS)


def test_several_events_and_the_larger_estimate():
    ev = [["2027-02-10", "drug decision"], ["2027-02-09", "investor day"]]
    r = hc.evaluate(card(j=0.03, other_events=ev), SETTINGS)
    assert " ".join(r.notes).index("investor day") < " ".join(r.notes).index("drug decision")
    assert r.implied_abs < r.past_abs and r.shares == r.shares_past_only
    high = hc.evaluate(card(other_events=ev), SETTINGS)
    assert high.shares == hc.evaluate(card(), SETTINGS).shares
    assert hc.evaluate(card(other_events=[["2027-02-04", "ruling"]]), SETTINGS).shares is None
    with pytest.raises(hc.CardError, match="other_events"):
        hc.evaluate(card(other_events=["2027-02-10"]), SETTINGS)


def test_advanced_rows_are_checked():
    c = wide()
    c["expiry_1"]["strikes"][0] = [95, 5.9, 6.0, 0.9]
    with pytest.raises(hc.CardError, match="five numbers"):
        hc.evaluate(c, SETTINGS)
    c = wide()
    c["expiry_1"]["strike"] = 100
    with pytest.raises(hc.CardError, match="not both"):
        hc.evaluate(c, SETTINGS)
    c = wide()
    c["expiry_1"]["strikes"][0][0] = 97.5
    with pytest.raises(hc.CardError, match="twice"):
        hc.evaluate(c, SETTINGS)


# ---------------------------------------------------------------- what the budget means
def test_budget_is_reported_as_a_quantile_not_a_maximum():
    r = hc.evaluate(card(), SETTINGS)
    x = r.at_limit
    assert x.at_target <= 0.01 < x.shortfall < x.stress < x.maximum
    assert x.maximum == pytest.approx(r.shares * 100 / 100_000)
    text = hc.render(r)
    assert (
        "1 report in 25 is worse" in text and "most you can lose (the whole position): 8.7% / 12.0%" in text
    )
    for word in ("cap ", "maximum loss"):
        assert word not in text
    assert "NOT a maximum" in hc.SETTINGS_TEMPLATE


def test_old_settings_name_still_works():
    old = {**{k: v for k, v in SETTINGS.items() if k != "loss_budget_pct"}, "loss_cap_pct": 1.0}
    assert hc.evaluate(card(), old) == hc.evaluate(card(), SETTINGS)
    with pytest.raises(hc.CardError, match="older name"):
        hc.evaluate(card(), {**SETTINGS, "loss_cap_pct": 1.0})


def test_t4_constants_by_integration():
    from scipy.integrate import quad

    def f(x):  # density of a t(4) scaled to SD 1
        return math.sqrt(2) * 0.375 * (1 + x * x / 2) ** -2.5

    p = quad(f, rule.MULT, math.inf)[0]
    assert p == pytest.approx(rule.TARGET_P_T4, rel=1e-6) and p == pytest.approx(0.04, abs=5e-4)
    assert quad(lambda x: x * f(x), rule.MULT, math.inf)[0] / p == pytest.approx(rule.SHORTFALL_SD, rel=1e-5)
    assert quad(f, rule.STRESS_SD, math.inf)[0] == pytest.approx(0.001, rel=1e-5)
