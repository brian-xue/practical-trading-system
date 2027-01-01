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
from pts.research.options_info.chain import trading_days
from pts.research.options_info.events import DAY, NORMAL_ABS
from pts.research.options_info.pricing import black

_spec = importlib.util.spec_from_file_location(
    "p7_earnings_card", Path(__file__).parents[1] / "scripts/p7_earnings_card.py"
)
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

SETTINGS = {"account_value": 100_000, "loss_cap_pct": 1.0, "typical_move_pct": 4.0, "interest_rate_pct": 4.0}


def leg(session, expiry, strike=100.0, spot=100.0, o=0.015, j=0.075, half=0.01, rate=0.04):
    n = trading_days(session, expiry, hc.HOLIDAYS)
    yrs = (expiry - session).days / 365
    F, D, T = spot * math.exp(rate * yrs), math.exp(-rate * yrs), n * DAY
    v = math.sqrt(((n - 1) * o * o + j * j) / T)
    out = {"date": expiry, "strike": strike}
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


@pytest.mark.parametrize("key", ["account_value", "loss_cap_pct"])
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
    assert "could lose more than your cap" in hc.render(hc.evaluate(card(shares_held=200), SETTINGS))


def test_command_line_round_trip(tmp_path, capsys):
    assert cli.main(["--new", "zzz", "--folder", str(tmp_path)]) == 0
    assert cli.main(["--new", "ZZZ", "--folder", str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ZZZ.toml", "ZZZ_2.toml", "settings.toml"]
    blank = tomllib.loads((tmp_path / "ZZZ.toml").read_text())
    assert set(blank) <= hc.CARD_KEYS
    assert cli.main(["ZZZ.toml", "--folder", str(tmp_path)]) == 1
    assert "account_value" in capsys.readouterr().err
    (tmp_path / "settings.toml").write_text("\n".join(f"{k} = {v}" for k, v in SETTINGS.items()))
    c = copy.deepcopy(card())
    lines = [f"{k} = {v!r}".replace("True", "true") for k, v in c.items() if not isinstance(v, dict)]
    for name in ("expiry_1", "expiry_2"):
        lines += [f"[{name}]", *(f"{k} = {v}" for k, v in c[name].items())]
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
    big = hc.evaluate(card(), {**SETTINGS, "loss_cap_pct": 20})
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
