"""Point-in-time guarantees for filing-text corpus statistics (Track B)."""

from __future__ import annotations

import random

import pandas as pd
import pytest

from pts.text import pit

SHARED = "This sentence about general economic conditions appears in many filings every year."
WORDS = "revenue margin litigation supply customer cyber pandemic tariff debt merger audit risk".split()


def _doc(rng: random.Random, n: int = 6, shared: bool = False) -> str:
    sents = [" ".join(rng.choice(WORDS) for _ in range(9)).capitalize() + "." for _ in range(n)]
    if shared:
        sents.append(SHARED)
    return " ".join(sents)


def _corpus(seed: int, n: int = 40):
    rng = random.Random(seed)
    t0 = pd.Timestamp("2015-01-05 17:00")
    out = []
    for _ in range(n):
        t = t0 + pd.Timedelta(days=rng.randint(0, 900), hours=rng.randint(0, 6))
        out.append((("10-K", "item_1a"), rng.randint(1, 15), t, _doc(rng, shared=rng.random() < 0.5)))
    return sorted(out, key=lambda r: r[2])


def test_february_filing_ignores_later_users_of_a_sentence():
    bp = pit.BoilerplateIndex(min_firms=5, window="expanding")
    g = ("10-K", "item_1a")
    bp.add(g, 1, "2018-02-10 16:30", SHARED)
    for firm in range(2, 6):  # four other companies use it only later that year
        bp.add(g, firm, f"2018-0{firm + 2}-15 12:00", SHARED)
    _, share_feb = bp.strip(g, SHARED, "2018-02-10 16:30")
    _, share_dec = bp.strip(g, SHARED, "2018-12-31")
    assert share_feb == 0.0  # the calendar-year grouping would have removed it here
    assert share_dec == 1.0


@pytest.mark.parametrize("window", pit.WINDOWS)
def test_appending_future_documents_never_changes_past_features(window):
    docs = _corpus(7)
    cut = docs[len(docs) // 2][2]
    past = [d for d in docs if d[2] <= cut]
    future = [d for d in docs if d[2] > cut]
    a = pit.build_boilerplate(past, 3, window, 365)
    b = pit.build_boilerplate(past + future, 3, window, 365)
    df_a, df_b = pit.DocFreqIndex(window, 365), pit.DocFreqIndex(window, 365)
    for g, f, t, x in past:
        df_a.add(g, f, t, x)
    for g, f, t, x in past + future:
        df_b.add(g, f, t, x)
    for g, _f, t, x in past:
        assert a.strip(g, x, t) == b.strip(g, x, t)
        assert df_a.tfidf(g, x, t) == df_b.tfidf(g, x, t)


def test_order_of_insertion_does_not_matter():
    docs = _corpus(11)
    shuffled = docs[:]
    random.Random(3).shuffle(shuffled)
    a = pit.build_boilerplate(docs, 3, "rolling", 365)
    b = pit.build_boilerplate(shuffled, 3, "rolling", 365)
    for g, _f, t, x in docs:
        assert a.strip(g, x, t) == b.strip(g, x, t)


def test_prior_year_uses_only_the_previous_calendar_year():
    bp = pit.BoilerplateIndex(min_firms=2, window="prior_year")
    g = ("10-Q", "mdna")
    bp.add(g, 1, "2019-03-01", SHARED)
    bp.add(g, 2, "2019-11-01", SHARED)
    assert bp.strip(g, SHARED, "2019-12-31")[1] == 0.0  # same year: not yet in the dictionary
    assert bp.strip(g, SHARED, "2020-06-30")[1] == 1.0
    assert bp.strip(g, SHARED, "2021-06-30")[1] == 0.0  # 2020 had no users


def test_rolling_window_forgets_old_documents():
    bp = pit.BoilerplateIndex(min_firms=2, window="rolling", lookback_days=365)
    g = ("10-K", "item_7")
    bp.add(g, 1, "2016-01-10", SHARED)
    bp.add(g, 2, "2016-02-10", SHARED)
    assert bp.strip(g, SHARED, "2016-06-01")[1] == 1.0
    assert bp.strip(g, SHARED, "2017-06-01")[1] == 0.0


def test_groups_do_not_share_statistics():
    bp = pit.BoilerplateIndex(min_firms=1, window="expanding")
    bp.add(("10-K", "item_1a"), 1, "2016-01-10", SHARED)
    assert bp.strip(("10-Q", "mdna"), SHARED, "2017-01-01")[1] == 0.0


def test_idf_counts_only_visible_documents():
    d = pit.DocFreqIndex("expanding")
    g = ("10-K", "item_1a")
    d.add(g, 1, "2016-01-10", "cyber risk rising")
    d.add(g, 2, "2016-05-10", "tariff risk rising")
    assert d.n_docs(g, "2016-03-01") == 1
    assert d.idf(g, "tariff", "2016-03-01") == pytest.approx(1 + __import__("math").log(2 / 1))
    assert d.idf(g, "tariff", "2016-06-01") == pytest.approx(1 + __import__("math").log(3 / 2))


def test_asof_rank_uses_only_values_known_then():
    panel = pd.DataFrame(
        {
            "cik": [1, 2, 3, 1],
            "available": pd.to_datetime(["2018-01-05", "2018-02-01", "2018-06-01", "2018-03-01"]),
            "sim": [0.9, 0.5, 0.1, 0.2],
            "sic_div": ["D", "D", "D", "D"],
        }
    )
    r = pit.asof_rank(panel, "2018-03-15", "sim", group="sic_div")
    assert set(r.index) == {1, 2}  # company 3 not yet filed
    assert r[1] < r[2]  # company 1's March value (0.2) replaces its January value
    future = pd.concat([panel, panel.assign(cik=9, available=pd.Timestamp("2019-01-01"), sim=0.0)])
    assert pit.asof_rank(future, "2018-03-15", "sim", group="sic_div").equals(r)


def test_unknown_window_rejected():
    with pytest.raises(ValueError):
        pit.BoilerplateIndex(window="calendar_year")
