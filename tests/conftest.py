import pandas as pd
import pytest

from pts.data.checks import expected_sessions
from pts.data.synthetic import make_synthetic


@pytest.fixture(scope="session")
def sessions():
    return expected_sessions(pd.Timestamp("2018-01-02"), pd.Timestamp("2021-12-31"))


@pytest.fixture(scope="session")
def synthetic(sessions):
    return make_synthetic(sessions, seed=11)
