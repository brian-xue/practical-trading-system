"""Market calendar for daily operation (XNYS through ``exchange_calendars``).

All times are timezone-aware UTC internally. A session is "finished" for our purposes once
its close plus a data delay has passed (end-of-day bars are not published at the bell). A
decision for session ``S`` must be written before the decision deadline: the open of the
next session minus a margin. After the deadline the decision is recorded as missed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import cached_property
from zoneinfo import ZoneInfo

import pandas as pd

NY = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class SessionInfo:
    session: date
    open_utc: datetime
    close_utc: datetime
    early_close: bool


class MarketCalendar:
    def __init__(self, name: str = "XNYS", start: str = "2019-01-01") -> None:
        import exchange_calendars as xcals

        self.name = name
        self._cal = xcals.get_calendar(name, start=start)

    @cached_property
    def _sessions(self) -> list[date]:
        return [ts.date() for ts in self._cal.sessions]

    @cached_property
    def _session_set(self) -> frozenset[date]:
        return frozenset(self._sessions)

    @cached_property
    def _early(self) -> frozenset[date]:
        out = set()
        for ts in self._cal.sessions:
            close = self._cal.session_close(ts).tz_convert(NY)
            if (close.hour, close.minute) < (16, 0):
                out.add(ts.date())
        return frozenset(out)

    @property
    def last_known_session(self) -> date:
        return self._sessions[-1]

    def is_session(self, d: date) -> bool:
        self._check_range(d)
        return d in self._session_set

    def _check_range(self, d: date) -> None:
        if d > self._sessions[-1]:
            raise ValueError(f"{d} is beyond the calendar's known range (last {self._sessions[-1]})")

    def info(self, d: date) -> SessionInfo:
        if not self.is_session(d):
            raise ValueError(f"{d} is not an {self.name} session")
        ts = pd.Timestamp(d)
        return SessionInfo(
            session=d,
            open_utc=self._cal.session_open(ts).to_pydatetime().astimezone(UTC),
            close_utc=self._cal.session_close(ts).to_pydatetime().astimezone(UTC),
            early_close=d in self._early,
        )

    def sessions_between(self, start: date, end: date) -> list[date]:
        """Sessions with start <= s <= end."""
        import bisect

        lo = bisect.bisect_left(self._sessions, start)
        hi = bisect.bisect_right(self._sessions, end)
        return self._sessions[lo:hi]

    def next_session(self, d: date) -> date:
        import bisect

        self._check_range(d)
        i = bisect.bisect_right(self._sessions, d)
        if i >= len(self._sessions):
            raise ValueError(f"no known session after {d}")
        return self._sessions[i]

    def prev_session(self, d: date) -> date:
        import bisect

        i = bisect.bisect_left(self._sessions, d)
        if i == 0:
            raise ValueError(f"no known session before {d}")
        return self._sessions[i - 1]

    def data_ready_utc(self, d: date, delay: timedelta) -> datetime:
        return self.info(d).close_utc + delay

    def latest_finished(self, now_utc: datetime, delay: timedelta) -> date | None:
        """Latest session whose close plus ``delay`` is at or before ``now_utc``."""
        now_utc = _utc(now_utc)
        day = now_utc.astimezone(NY).date()
        candidates = self.sessions_between(day - timedelta(days=14), day)
        for s in reversed(candidates):
            if self.data_ready_utc(s, delay) <= now_utc:
                return s
        return None

    def decision_deadline_utc(self, d: date, margin: timedelta) -> datetime:
        return self.info(self.next_session(d)).open_utc - margin


def _utc(t: datetime) -> datetime:
    if t.tzinfo is None:
        raise ValueError("naive datetime; pass a timezone-aware time")
    return t.astimezone(UTC)
