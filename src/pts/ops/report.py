"""Daily decision and portfolio reports, derived from the ledger.

Reports are views: they can be regenerated at any time from the ledger, which stays the
record. Each report states where its numbers come from (forward observation, rehearsal on
synthetic data, or retrospective reconstruction) in its first lines.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

LABELS = {
    "forward": "FORWARD OBSERVATION (decisions recorded before the next open)",
    "rehearsal": "REHEARSAL ON SYNTHETIC DATA (not a market observation)",
    "reconstruction": "RETROSPECTIVE RECONSTRUCTION (computed after the fact; not a forward record)",
}


def session_summary(ledger, cfg: dict, s: date) -> dict:
    iso = s.isoformat()
    data = ledger.payload(f"data:{iso}")
    out = {
        "session": iso,
        "provenance": ledger.provenance,
        "config_version": cfg["version"],
        "data": {
            "status": data["status"],
            "source": data["source"],
            "snapshot_id": data["snapshot_id"],
            "problems": data["problems"],
            "closes": {k: v["close"] for k, v in data["bars"].items()},
        },
        "portfolios": {},
        "alerts": [],
    }
    cap = float(cfg["capital"])
    for name in sorted(cfg["portfolios"]):
        book = ledger.payload(f"book:{name}:{iso}")
        dec = ledger.payload(f"decision:{name}:{iso}")
        prev_eq = _prev_equity(ledger, name, iso, cap)
        eq = book["equity"]
        out["portfolios"][name] = {
            "strategy": cfg["portfolios"][name]["strategy"],
            "equity": eq,
            "cash": book["cash"],
            "holdings": book["book"]["shares"],
            "marks": book["book"]["marks"],
            "carried_marks": book["carried_marks"],
            "day_return": eq / prev_eq - 1.0 if prev_eq else None,
            "return_since_start": eq / cap - 1.0,
            "fills_at_open": book["fills"],
            "unfilled_at_open": book["unfilled"],
            "corporate_actions": book["corporate_actions"],
            "decision": dec["action"],
            "reason": dec["reason"],
            "orders_for_next_open": dec["orders"],
            "risk_interventions": dec["risk_interventions"],
        }
    for rec in ledger.of_kind("alert"):
        p = rec["payload"]
        if p.get("session") == iso or iso in p.get("message", ""):
            out["alerts"].append({k: p[k] for k in ("level", "code", "message")})
    return out


def _prev_equity(ledger, name: str, iso: str, cap: float) -> float:
    best = None
    for rec in ledger.of_kind("book"):
        p = rec["payload"]
        if p["portfolio"] == name and p["session"] < iso:
            best = p["equity"]
    return cap if best is None else best


def render_markdown(summary: dict) -> str:
    s = summary
    lines = [
        f"# Shadow portfolios, session {s['session']}",
        "",
        f"**{LABELS[s['provenance']]}**. Config {s['config_version']}. No broker orders.",
        "",
        f"Data: {s['data']['status']} from {s['data']['source']} (snapshot {s['data']['snapshot_id']}).",
    ]
    if s["data"]["problems"]:
        lines.append("Data problems: " + "; ".join(f"{k}: {v}" for k, v in s["data"]["problems"].items()))
    lines += [
        "",
        "| Portfolio | Strategy | Equity | Day | Since start | Cash | Decision |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for name, p in s["portfolios"].items():
        day = "n/a" if p["day_return"] is None else f"{p['day_return']:+.2%}"
        lines.append(
            f"| {name} | {p['strategy']} | ${p['equity']:,.2f} | {day} | {p['return_since_start']:+.2%} "
            f"| ${p['cash']:,.2f} | {p['decision']} |"
        )
    for name, p in s["portfolios"].items():
        lines += ["", f"## {name}: {p['decision']}", "", f"Reason: {p['reason']}."]
        if p["holdings"]:
            hold = ", ".join(f"{q} {sym} @ {p['marks'][sym]:.2f}" for sym, q in p["holdings"].items())
            lines.append(f"Holdings at the close: {hold}.")
        if p["carried_marks"]:
            lines.append(f"Marks carried from an earlier close: {', '.join(p['carried_marks'])}.")
        for ca in p["corporate_actions"]:
            lines.append(f"Corporate action: {json.dumps(ca, sort_keys=True)}.")
        for f in p["fills_at_open"]:
            lines.append(
                f"Filled at the open: {f['side']} {f['qty']} {f['symbol']} @ {f['price']:.2f}"
                f" (cost ${f['fee']:.2f})."
            )
        for u in p["unfilled_at_open"]:
            lines.append(f"Not filled: {u['side']} {u['unfilled_qty']} {u['symbol']} ({u['reason']}).")
        for o in p["orders_for_next_open"]:
            lines.append(f"Order for the next open: {o['side']} {o['qty']} {o['symbol']} ({o['reason']}).")
        for iv in p["risk_interventions"]:
            lines.append(f"Risk check {iv['rule']}: {iv.get('detail', '')}.")
    if s["alerts"]:
        lines += ["", "## Alerts", ""] + [f"- {a['level']}: {a['message']}" for a in s["alerts"]]
    return "\n".join(lines) + "\n"


def write_daily_report(runner, s: date) -> Path:
    summary = session_summary(runner.ledger, runner.cfg, s)
    out = runner.state / "reports" / "daily"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{s.isoformat()}.json").write_text(
        json.dumps(summary, indent=1, sort_keys=True, allow_nan=False) + "\n"
    )
    path = out / f"{s.isoformat()}.md"
    path.write_text(render_markdown(summary))
    return path
