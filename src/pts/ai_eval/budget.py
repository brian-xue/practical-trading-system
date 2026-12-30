"""Hard spending cap with a per-call cost ledger.

Revision 5.1 (2026-12-30). ``cap_usd`` is a cap on everything the ledger records in the current
UTC calendar month, across experiments and runs, because the ledger for paid runs is one shared
file (``default_ledger()``), not one per output folder. ``run_cap_usd`` optionally caps this run.

Before every paid call the adapter asks ``reserve`` for the call's worst-case cost. If the month's
spend + open reservations + that worst case would pass a cap, the call is refused. Then:

- ``dispatch`` writes the worst case to the ledger as a pending line *before* the request leaves
  the machine, so even a killed process leaves its possible cost counted;
- ``settle`` appends the difference between the actual cost (from the provider's reported token
  counts) and the pending amount;
- ``charge_uncertain`` leaves the pending worst case in place when the call failed in a way that
  may still have been billed (timeout, dropped connection, server error);
- ``release`` refunds the pending amount only when the provider refused the request (HTTP 4xx),
  which is not billed.

The ledger is append-only JSON lines and is reread on start; its sum is the month's spend.
``already_paid`` lets the runner refuse to pay twice for the same request.

Revision 5.2: on start the ledger's open pending charges (a pending line with no later reconcile,
refund or uncertain line for the same call) are loaded back, so a batch collected by a later run
reconciles against the worst case already counted instead of adding its actual cost on top.

Revision 5.4 (review of 5.3). Two processes could each reserve under the cap from their own copy
of the ledger (12 spent under a 10 cap), and a settle or refund written in a later month than its
pending charge moved money between months (-6 spent, 16 available). Now:

- every ledger change runs under an exclusive file lock (``<ledger>.lock``) and starts by rereading
  the whole ledger, so the check and the write are one step for all processes on the machine;
- a non-zero reservation is written to the ledger at once (a pending line), not kept in memory, so
  another process sees it and a crash before dispatch leaves it counted (released only by an
  explicit ``release``); ``dispatch`` only records that the request left;
- every line carries ``month``: a reconcile, refund or uncertain line takes the month of the pending
  line it closes, so a December batch collected in January settles in December;
- open pending charges from any other month also count against the current month's room, so the
  room left never exceeds the cap minus everything that may still be billed;
- ``remaining_usd`` rereads the ledger and is clamped to at most the cap (and the run cap).
"""

from __future__ import annotations

import fcntl
import json
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class BudgetExceeded(RuntimeError):
    pass


def default_ledger() -> Path:
    """One ledger for every paid run on this machine (override with PTS_AI_LEDGER, e.g. in tests)."""
    env = os.environ.get("PTS_AI_LEDGER", "").strip()
    return Path(env) if env else ROOT / "runs" / "ai" / "spend_ledger.jsonl"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _month(ts: str | None = None) -> str:
    return (ts or _now())[:7]


@dataclass
class _State:
    spent: float = 0.0  # this month, by line month
    by_task: dict = field(default_factory=dict)
    other_open: float = 0.0  # open pending charges attributed to other months
    pending: dict = field(default_factory=dict)  # cid -> (usd, month)
    net: dict = field(default_factory=dict)
    settled: set = field(default_factory=set)


def _load(path: Path, month: str) -> _State:
    st = _State()
    if not path.exists():
        return st
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        cid, usd = r["call_id"], float(r["usd"])
        m = r.get("month") or _month(r.get("ts"))
        st.net[cid] = st.net.get(cid, 0.0) + usd
        if r.get("dispatched"):
            pass  # a marker: changes no amount and closes nothing
        elif r.get("pending"):
            st.pending[cid] = (usd, m)
        else:
            st.pending.pop(cid, None)  # reconciled, refunded or left as uncertain
            if not r.get("uncertain") and not r.get("refused"):
                st.settled.add(cid)
        if m == month:
            st.spent += usd
            st.by_task[r["task"]] = st.by_task.get(r["task"], 0.0) + usd
    st.other_open = sum(u for u, m in st.pending.values() if m != month)
    return st


@dataclass
class Budget:
    cap_usd: float  # cap on the ledger's total for the current UTC month
    log_path: Path
    per_task_cap_usd: dict[str, float] = field(default_factory=dict)
    run_cap_usd: float | None = None
    retry_uncertain: bool = False  # owner's choice to resend calls whose billing is unknown
    spent_usd: float = 0.0  # ledger total this month (all runs), as of the last reread
    run_spent_usd: float = 0.0  # this run only
    by_task: dict[str, float] = field(default_factory=dict)
    _reserved: dict[str, float] = field(default_factory=dict)  # this run's open reservations
    _pending: dict[str, float] = field(default_factory=dict)
    _net: dict[str, float] = field(default_factory=dict)
    _settled: set = field(default_factory=set)
    _other_open: float = 0.0

    def __post_init__(self):
        self.log_path = Path(self.log_path)
        if self.cap_usd < 0 or (self.run_cap_usd is not None and self.run_cap_usd < 0):
            raise ValueError("cap must be >= 0")
        self._refresh()

    # ------------------------------------------------------------ ledger access

    @contextmanager
    def _locked(self):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(self.log_path) + ".lock", "a") as lk:
            fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
            try:
                self._refresh()
                yield
            finally:
                fcntl.flock(lk.fileno(), fcntl.LOCK_UN)

    def _refresh(self) -> None:
        st = _load(self.log_path, _month())
        self.spent_usd, self.by_task, self._other_open = st.spent, st.by_task, st.other_open
        self._pending = {c: u for c, (u, _) in st.pending.items()}
        self._pending_month = {c: m for c, (_, m) in st.pending.items()}
        self._net, self._settled = st.net, st.settled

    def _room(self) -> float:
        # Reservations already written to the ledger are counted there (pending); only the rest here.
        held = sum(v for c, v in self._reserved.items() if c not in self._pending)
        left = self.cap_usd - self.spent_usd - self._other_open - held
        left = min(left, self.cap_usd)
        if self.run_cap_usd is not None:
            left = min(left, self.run_cap_usd - self.run_spent_usd - held, self.run_cap_usd)
        return left

    @property
    def remaining_usd(self) -> float:
        if self.log_path.exists():
            self._refresh()
        return self._room()

    def already_paid(self, call_id: str) -> bool:
        """True if the ledger holds a net positive charge (paid, or possibly paid) for this call.
        With ``retry_uncertain`` a call that only has a pending or uncertain charge (no answer was
        recorded) may be sent again; its earlier worst case stays counted."""
        self._refresh()
        if self._net.get(call_id, 0.0) <= 1e-12:
            return False
        return not (self.retry_uncertain and call_id not in self._settled)

    def is_settled(self, call_id: str) -> bool:
        """True once an actual cost has been recorded for this call."""
        return call_id in self._settled

    def is_pending(self, call_id: str) -> bool:
        """True while the call's worst case is on the ledger as an open pending charge."""
        return call_id in self._pending

    def _append(self, call_id: str, task: str, record: dict, month: str | None = None) -> None:
        usd = float(record["usd"])
        m = month or _month()
        self.run_spent_usd += usd
        line = {"ts": _now(), "month": m, "call_id": call_id, "task": task, **record}
        with self.log_path.open("a") as fh:
            fh.write(json.dumps(line, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        self._refresh()

    # ------------------------------------------------------------ operations

    def reserve(self, call_id: str, task: str, worst_usd: float) -> None:
        with self._locked():
            if worst_usd > self._room() + 1e-12:
                raise BudgetExceeded(
                    f"call {call_id} could cost ${worst_usd:.4f}; "
                    f"${max(self._room(), 0):.4f} left under the caps "
                    f"(month ${self.cap_usd:.2f}, run {self.run_cap_usd})"
                )
            tcap = self.per_task_cap_usd.get(task)
            if tcap is not None and self.by_task.get(task, 0.0) + worst_usd > tcap + 1e-12:
                raise BudgetExceeded(f"task {task} would pass its ${tcap:.2f} cap")
            self._reserved[call_id] = worst_usd
            if worst_usd <= 0:
                return  # nothing to hold; no ledger line
            self._append(call_id, task, {"usd": round(worst_usd, 6), "pending": True, "reserved": True})

    def dispatch(self, call_id: str, task: str, meta: dict | None = None) -> None:
        """Record that the request is leaving the machine (its worst case is already pending)."""
        with self._locked():
            if self._reserved.pop(call_id, None) is not None and call_id not in self._pending:
                return  # a zero-cost reservation
            m = self._pending_month.get(call_id)
            self._append(call_id, task, {**(meta or {}), "usd": 0.0, "dispatched": True}, m)

    def settle(self, call_id: str, task: str, record: dict) -> None:
        actual = float(record["usd"])
        with self._locked():
            self._reserved.pop(call_id, None)
            if call_id in self._pending:
                held, m = self._pending[call_id], self._pending_month[call_id]
                extra = {"usd_actual": round(actual, 6), "usd": round(actual - held, 6), "reconcile": True}
                if actual > held + 1e-12:
                    extra["exceeded_reservation_usd"] = round(actual - held, 6)
                self._append(call_id, task, {**record, **extra}, m)
                return
            self._append(call_id, task, record)

    def charge_uncertain(self, call_id: str, task: str, record: dict) -> None:
        """The call failed after it may have reached the provider: keep the whole worst case."""
        with self._locked():
            self._reserved.pop(call_id, None)
            if call_id in self._pending:
                m = self._pending_month[call_id]
                self._append(call_id, task, {**record, "usd": 0.0, "uncertain": True}, m)
            else:
                self._append(call_id, task, {**record, "usd": 0.0, "uncertain": True})

    def release(self, call_id: str, task: str = "", reason: str = "") -> None:
        """Drop a reservation, or refund a pending charge, for a call the provider refused (4xx)
        or that never left the machine."""
        with self._locked():
            self._reserved.pop(call_id, None)
            if call_id in self._pending:
                held, m = self._pending[call_id], self._pending_month[call_id]
                self._append(
                    call_id, task, {"usd": round(-held, 6), "refused": True, "reason": reason[:200]}, m
                )
