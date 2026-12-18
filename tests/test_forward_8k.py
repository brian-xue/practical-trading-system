"""H-E2 forward collector: evening window, event selection, due vs late, reactions, guards."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from pts import forward_8k as f8
from pts.data import edgar
from pts.data.checks import expected_sessions

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

SESS = expected_sessions(pd.Timestamp("2027-01-01"), pd.Timestamp("2027-12-31"))
CH = edgar.session_close_hours(SESS)


def ny(s: str) -> datetime:
    return pd.Timestamp(s, tz="America/New_York").to_pydatetime().astimezone(UTC)


# ----------------------------------------------------------------------------- window


def test_window_weekday_evening():
    t, n = f8.run_window(ny("2027-02-03 17:05"), SESS, CH)  # Wednesday
    assert (t, n) == (pd.Timestamp("2027-02-03"), pd.Timestamp("2027-02-04"))


def test_window_before_bar_latency_uses_previous_session_and_is_too_late():
    # 16:30: today's bar is not ready, so T would be yesterday and N today, whose open has passed
    with pytest.raises(f8.WindowError):
        f8.run_window(ny("2027-02-03 16:30"), SESS, CH)


def test_window_early_morning_still_on_time():
    t, n = f8.run_window(ny("2027-02-04 09:29"), SESS, CH)
    assert (t, n) == (pd.Timestamp("2027-02-03"), pd.Timestamp("2027-02-04"))
    with pytest.raises(f8.WindowError):
        f8.run_window(ny("2027-02-04 09:30"), SESS, CH)


def test_window_allow_late_only_skips_the_open_check():
    # Wednesday 11:00: the record for Wednesday is late, but a dry run may still look at Tuesday
    with pytest.raises(f8.WindowError):
        f8.run_window(ny("2027-02-03 11:00"), SESS, CH)
    t, n = f8.run_window(ny("2027-02-03 11:00"), SESS, CH, allow_late=True)
    assert (t.date().isoformat(), n.date().isoformat()) == ("2027-02-02", "2027-02-03")


def test_window_weekend_and_holiday():
    t, n = f8.run_window(ny("2027-02-13 12:00"), SESS, CH)  # Saturday; Monday Feb 15 is a holiday
    assert (t, n) == (pd.Timestamp("2027-02-12"), pd.Timestamp("2027-02-16"))


def test_window_early_close_day():
    # 2027-11-26 is the day after Thanksgiving: 13:00 close, bar ready at 14:00
    t, n = f8.run_window(ny("2027-11-26 14:05"), SESS, CH)
    assert (t, n) == (pd.Timestamp("2027-11-26"), pd.Timestamp("2027-11-29"))


# ----------------------------------------------------------------------------- selection


def filing(acc, cik, items, accepted, *, amend=False):
    its = items.split(",") if items else []
    return {
        "cik": cik,
        "accession": acc,
        "form": "8-K/A" if amend else "8-K",
        "is_amendment": amend,
        "filing_date": pd.Timestamp(accepted).normalize(),
        "acceptance_raw": accepted,
        "primary_document": "x.htm",
        "items": ",".join(sorted(its)),
        "material_agreement": "1.01" in its,
        "earnings": "2.02" in its,
        "acceptance_local": pd.Timestamp(accepted),
    }


def frame(*rows):
    return pd.DataFrame(list(rows))


def test_candidates_core_filter_dedup_and_earnings():
    f = frame(
        filing("a1", 1, "1.01,9.01", "2027-02-01 10:00"),  # core
        filing("a2", 1, "1.01", "2027-02-01 12:00"),  # same issuer, same response session: dropped
        filing("b1", 2, "1.01,2.03", "2027-02-01 10:00"),  # financing: not core
        filing("c1", 3, "1.01", "2027-02-01 10:00", amend=True),  # amendment
        filing("d1", 4, "1.01", "2027-02-01 10:00"),  # not a member
        filing("e1", 5, "1.01", "2027-02-01 10:00"),  # earnings known before entry
        filing("e2", 5, "2.02", "2027-02-01 16:30"),
        filing("g1", 6, "1.01", "2027-02-01 17:00"),  # after the close: next response session
    )
    ev, steps = f8.candidates(f, {1, 2, 3, 5, 6}, SESS, CH)
    assert sorted(ev["accession"]) == ["a1", "g1"]
    assert steps["core"] == 3 and steps["no_earnings_known_at_entry"] == 2
    a1 = ev.set_index("accession").loc["a1"]
    assert a1["reaction_window_start"] == pd.Timestamp("2027-01-29")
    assert a1["reaction_window_end"] == pd.Timestamp("2027-02-02")
    assert a1["portfolio_entry_session"] == pd.Timestamp("2027-02-03")
    g1 = ev.set_index("accession").loc["g1"]
    assert g1["reaction_window_end"] == pd.Timestamp("2027-02-03")


def test_due_and_late_split():
    f = frame(
        filing("a1", 1, "1.01", "2027-02-01 10:00"),  # window ends 02-02
        filing("g1", 6, "1.01", "2027-02-01 17:00"),  # window ends 02-03
        filing("h1", 7, "1.01", "2027-01-27 10:00"),  # window ends 01-28, entry 01-29 < activation
    )
    ev, _ = f8.candidates(f, {1, 6, 7}, SESS, CH)
    due, late = f8.split_due_and_late(ev, pd.Timestamp("2027-02-03"), set(), pd.Timestamp("2027-02-01"))
    assert list(due["accession"]) == ["g1"]
    assert list(late["accession"]) == ["a1"]
    _, late2 = f8.split_due_and_late(ev, pd.Timestamp("2027-02-03"), {"a1"}, pd.Timestamp("2027-02-01"))
    assert late2.empty


def test_reactions_direction_skip_and_share_class():
    f = frame(
        filing("g1", 6, "1.01", "2027-02-01 17:00"),
        filing("k1", 8, "1.01", "2027-02-01 17:00"),
        filing("z1", 9, "1.01", "2027-02-01 17:00"),
        filing("m1", 10, "1.01", "2027-02-01 17:00"),
    )
    ev, _ = f8.candidates(f, {6, 8, 9, 10}, SESS, CH)
    due, _ = f8.split_due_and_late(ev, pd.Timestamp("2027-02-03"), set(), pd.Timestamp("2027-02-01"))
    a, b = pd.Timestamp("2027-02-01"), pd.Timestamp("2027-02-03")
    closes = pd.DataFrame(
        [
            ("SPY", a, 100.0),
            ("SPY", b, 101.0),
            ("BBB", a, 50.0),
            ("BBB", b, 53.0),  # +6% vs +1%: long
            ("AAA", a, 10.0),  # share class without the end close: skipped for BBB
            ("CCC", a, 20.0),
            ("CCC", b, 19.0),  # -5% vs +1%: short
            ("ZZZ", a, 40.0),
            ("ZZZ", b, 40.4),  # +1% vs +1%: zero reaction
        ],
        columns=["symbol", "session", "close"],
    )
    rows, skipped = f8.reactions(due, closes, {6: ["AAA", "BBB"], 8: ["CCC"], 9: ["ZZZ"], 10: ["MMM"]})
    got = rows.set_index("symbol")
    assert got.loc["BBB", "direction"] == 1.0 and got.loc["BBB", "reaction"] == pytest.approx(0.05)
    assert got.loc["CCC", "direction"] == -1.0 and got.loc["CCC", "reaction"] == pytest.approx(-0.06)
    reasons = {s["accession"]: s["reason"] for s in skipped}
    assert reasons == {"z1": "zero reaction", "m1": "no member symbol with both reaction closes"}


def test_earnings_known_only_after_entry_does_not_remove_event():
    base = [filing("g1", 6, "1.01", "2027-02-01 17:00")]
    later = [*base, filing("x9", 6, "2.02", "2027-02-04 09:15")]  # tradable only from 02-05; entry is 02-04
    e1, _ = f8.candidates(frame(*base), {6}, SESS, CH)
    e2, _ = f8.candidates(frame(*later), {6}, SESS, CH)
    # an earnings 8-K tradable only after the entry open never removes the event
    assert list(e1["accession"]) == list(e2["accession"]) == ["g1"]
    known = [*base, filing("x8", 6, "2.02", "2027-02-04 08:00")]  # tradable at the 02-04 open
    e3, _ = f8.candidates(frame(*known), {6}, SESS, CH)
    assert e3.empty


# ----------------------------------------------------------------------------- guards


def test_registry_entry_matches_frozen_spec():
    import forward_8k

    entry = forward_8k.registry_entry()
    assert entry["signal_id"] == f8.SIGNAL_ID and entry["activation_date"] == "2027-02-01"


def test_record_refuses_before_activation_without_dry_run(monkeypatch, capsys):
    import forward_8k

    monkeypatch.setattr(forward_8k, "datetime", _Fixed(ny("2027-01-20 18:00")))
    assert forward_8k.main(["record"]) == 2
    assert "dry-run" in capsys.readouterr().out


def test_real_record_still_refuses_after_the_open(monkeypatch, capsys):
    import forward_8k

    monkeypatch.setattr(forward_8k, "datetime", _Fixed(ny("2027-02-03 11:00")))
    assert forward_8k.main(["record"]) == 2
    assert "too late" in capsys.readouterr().out


class _Fixed:
    def __init__(self, t):
        self.t = t

    def now(self, tz=None):
        return self.t
