"""Hard spending cap with a per-call cost log.

Before every paid call the runner asks ``reserve`` for the call's worst-case cost (all input
uncached, output at its cap). If spent + reserved + worst case would exceed the cap, the call is
refused and the run stops. After the call ``settle`` records the actual cost from the provider's
reported token counts. The log is append-only JSON lines, one line per call, and the ledger is
rebuilt from it on restart, so a crashed run cannot forget what it spent.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Budget:
    cap_usd: float
    log_path: Path
    per_task_cap_usd: dict[str, float] = field(default_factory=dict)
    spent_usd: float = 0.0
    by_task: dict[str, float] = field(default_factory=dict)
    _reserved: dict[str, float] = field(default_factory=dict)

    def __post_init__(self):
        self.log_path = Path(self.log_path)
        if self.cap_usd < 0:
            raise ValueError("cap must be >= 0")
        if self.log_path.exists():
            for line in self.log_path.read_text().splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                self.spent_usd += r["usd"]
                self.by_task[r["task"]] = self.by_task.get(r["task"], 0.0) + r["usd"]

    @property
    def remaining_usd(self) -> float:
        return self.cap_usd - self.spent_usd - sum(self._reserved.values())

    def reserve(self, call_id: str, task: str, worst_usd: float) -> None:
        if worst_usd > self.remaining_usd + 1e-12:
            raise BudgetExceeded(
                f"call {call_id} could cost ${worst_usd:.4f}; "
                f"${self.remaining_usd:.4f} of ${self.cap_usd:.2f} left"
            )
        tcap = self.per_task_cap_usd.get(task)
        if tcap is not None and self.by_task.get(task, 0.0) + worst_usd > tcap + 1e-12:
            raise BudgetExceeded(f"task {task} would pass its ${tcap:.2f} cap")
        self._reserved[call_id] = worst_usd

    def settle(self, call_id: str, task: str, record: dict) -> None:
        self._reserved.pop(call_id, None)
        usd = float(record["usd"])
        self.spent_usd += usd
        self.by_task[task] = self.by_task.get(task, 0.0) + usd
        line = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "call_id": call_id,
            "task": task,
            **record,
        }
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a") as fh:
            fh.write(json.dumps(line, sort_keys=True) + "\n")

    def release(self, call_id: str) -> None:
        """Drop a reservation for a call that failed before the provider billed anything."""
        self._reserved.pop(call_id, None)
