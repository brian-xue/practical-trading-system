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
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class BudgetExceeded(RuntimeError):
    pass


def default_ledger() -> Path:
    """One ledger for every paid run on this machine (override with PTS_AI_LEDGER, e.g. in tests)."""
    env = os.environ.get("PTS_AI_LEDGER", "").strip()
    return Path(env) if env else ROOT / "runs" / "ai" / "spend_ledger.jsonl"


def _month(ts: str | None = None) -> str:
    return (ts or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))[:7]


@dataclass
class Budget:
    cap_usd: float  # cap on the ledger's total for the current UTC month
    log_path: Path
    per_task_cap_usd: dict[str, float] = field(default_factory=dict)
    run_cap_usd: float | None = None
    retry_uncertain: bool = False  # owner's choice to resend calls whose billing is unknown
    spent_usd: float = 0.0  # ledger total this month (all runs)
    run_spent_usd: float = 0.0  # this run only
    by_task: dict[str, float] = field(default_factory=dict)
    _reserved: dict[str, float] = field(default_factory=dict)
    _pending: dict[str, float] = field(default_factory=dict)
    _net: dict[str, float] = field(default_factory=dict)
    _settled: set = field(default_factory=set)

    def __post_init__(self):
        self.log_path = Path(self.log_path)
        if self.cap_usd < 0 or (self.run_cap_usd is not None and self.run_cap_usd < 0):
            raise ValueError("cap must be >= 0")
        if self.log_path.exists():
            now = _month()
            for line in self.log_path.read_text().splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                cid = r["call_id"]
                self._net[cid] = self._net.get(cid, 0.0) + r["usd"]
                if r.get("pending"):
                    self._pending[cid] = float(r["usd"])
                else:
                    self._pending.pop(cid, None)  # reconciled, refunded or left as uncertain
                if not r.get("pending") and not r.get("uncertain") and not r.get("refused"):
                    self._settled.add(cid)
                if _month(r.get("ts")) != now:
                    continue
                self.spent_usd += r["usd"]
                self.by_task[r["task"]] = self.by_task.get(r["task"], 0.0) + r["usd"]

    @property
    def remaining_usd(self) -> float:
        held = sum(self._reserved.values())
        left = self.cap_usd - self.spent_usd - held
        if self.run_cap_usd is not None:
            left = min(left, self.run_cap_usd - self.run_spent_usd - held)
        return left

    def already_paid(self, call_id: str) -> bool:
        """True if the ledger holds a net positive charge (paid, or possibly paid) for this call.
        With ``retry_uncertain`` a call that only has a pending or uncertain charge (no answer was
        recorded) may be sent again; its earlier worst case stays counted."""
        if self._net.get(call_id, 0.0) <= 1e-12:
            return False
        return not (self.retry_uncertain and call_id not in self._settled)

    def is_settled(self, call_id: str) -> bool:
        """True once an actual cost has been recorded for this call."""
        return call_id in self._settled

    def is_pending(self, call_id: str) -> bool:
        """True while the call's worst case is on the ledger as an open pending charge."""
        return call_id in self._pending

    def reserve(self, call_id: str, task: str, worst_usd: float) -> None:
        if worst_usd > self.remaining_usd + 1e-12:
            raise BudgetExceeded(
                f"call {call_id} could cost ${worst_usd:.4f}; "
                f"${max(self.remaining_usd, 0):.4f} left under the caps "
                f"(month ${self.cap_usd:.2f}, run {self.run_cap_usd})"
            )
        tcap = self.per_task_cap_usd.get(task)
        if tcap is not None and self.by_task.get(task, 0.0) + worst_usd > tcap + 1e-12:
            raise BudgetExceeded(f"task {task} would pass its ${tcap:.2f} cap")
        self._reserved[call_id] = worst_usd

    def _write(self, call_id: str, task: str, record: dict) -> None:
        usd = float(record["usd"])
        self.spent_usd += usd
        self.run_spent_usd += usd
        self.by_task[task] = self.by_task.get(task, 0.0) + usd
        self._net[call_id] = self._net.get(call_id, 0.0) + usd
        if not record.get("pending") and not record.get("uncertain") and not record.get("refused"):
            self._settled.add(call_id)
        line = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "call_id": call_id,
            "task": task,
            **record,
        }
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a") as fh:
            fh.write(json.dumps(line, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def dispatch(self, call_id: str, task: str, meta: dict | None = None) -> None:
        """Turn the reservation into a pending ledger charge just before the request is sent."""
        held = self._reserved.pop(call_id)
        self._pending[call_id] = held
        self._write(call_id, task, {**(meta or {}), "usd": round(held, 6), "pending": True})

    def settle(self, call_id: str, task: str, record: dict) -> None:
        actual = float(record["usd"])
        if call_id in self._pending:
            held = self._pending.pop(call_id)
            extra = {"usd_actual": round(actual, 6), "usd": round(actual - held, 6), "reconcile": True}
            if actual > held + 1e-12:
                extra["exceeded_reservation_usd"] = round(actual - held, 6)
            self._write(call_id, task, {**record, **extra})
            return
        held = self._reserved.pop(call_id, None)
        if held is not None and actual > held + 1e-12:
            record = {**record, "exceeded_reservation_usd": round(actual - held, 6)}
        self._write(call_id, task, record)

    def charge_uncertain(self, call_id: str, task: str, record: dict) -> None:
        """The call failed after it may have reached the provider: keep the whole worst case."""
        if call_id in self._pending:
            self._pending.pop(call_id)
            self._write(call_id, task, {**record, "usd": 0.0, "uncertain": True})
        else:
            held = self._reserved.pop(call_id, 0.0)
            self._write(call_id, task, {**record, "usd": round(held, 6), "uncertain": True})

    def release(self, call_id: str, task: str = "", reason: str = "") -> None:
        """Drop a reservation, or refund a pending charge, for a call the provider refused (4xx)."""
        self._reserved.pop(call_id, None)
        if call_id in self._pending:
            held = self._pending.pop(call_id)
            self._write(call_id, task, {"usd": round(-held, 6), "refused": True, "reason": reason[:200]})
