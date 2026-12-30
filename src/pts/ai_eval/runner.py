"""One prompt per item, parse, score. Outputs are saved as JSON lines so scoring can be rerun from
the recording without paying again.

Revision 5.1: the output file is appended to, never truncated. An item already recorded in it is
scored from the recording and not sent again, so a rerun after a crash pays only for what is
missing. A deliberate repeat of an item needs a new item id (for example ``ITEM#r2``).

Revision 5.2: a batch answer is appended (and flushed) the moment it is read, and an adapter that
only replays a recording (``records = False``) never writes a placeholder for an answer it does
not have, so a missing batch result stays missing and can be collected or resent later.

Revision 5.3: each record keeps the provider's stop value, the cap and the attempt. An answer cut
off by the cap (``adapters.is_truncated``) is scored as ``truncated``, never as a model error, and
is counted in the summary; a group or field kind with a cut-off answer has no verdict
("incomplete"). ``resend_truncated`` resends only cut-off answers, deliberately and capped: at most
``max_items`` per run, each at twice its previous cap (never above ``RESEND_CAP_MAX``), at most two
resends per item, through the same budget guards; the later record wins.

Revision 5.4: each record carries a ``binding`` (adapters.binding_for: model, effort, task, item id,
system prompt and the full user message with the document). A saved answer is reused only when the
binding matches; otherwise ``StaleRecord`` is raised, so a changed document, prompt, model or
setting under an old item id never replays the old answer."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from .adapters import (
    CAPS,
    MAX_ATTEMPTS,
    RESEND_CAP_MAX,
    Request,
    StaleRecord,
    adapter_binding,
    is_truncated,
)
from .budget import Budget
from .schemas import X2_SCHEMA, SchemaError, parse, x1_schema
from .scoring import score_field, summarise_x1, summarise_x2, x1_verdicts

PROMPTS = Path(__file__).resolve().parents[3] / "experiments" / "ai"


def load_prompt(exp: str, name: str) -> str:
    return (PROMPTS / exp / "prompts" / name).read_text()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def x1_request(
    item_id: str,
    doc: str,
    field_ids: list[str],
    *,
    system: str,
    template: str,
    batch: bool = False,
    asks: dict[str, str] | None = None,
) -> Request:
    """``asks`` optionally adds what is wanted for a field, e.g. the period the value must be for."""
    asks = asks or {}
    lines = "\n".join(f"- {f}: {asks[f]}" if asks.get(f) else f"- {f}" for f in field_ids)
    user = template.replace("{FIELDS}", lines).replace("{DOCUMENT}", doc)
    return Request("X1", item_id, system, user, max_out=CAPS["X1"], batch=batch)


def recorded(out_path: Path) -> dict[str, dict]:
    """Outputs already saved in ``out_path`` (item_id -> record); later lines win."""
    out_path = Path(out_path)
    if not out_path.exists():
        return {}
    done = {}
    for line in out_path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if str(r.get("model", "")).startswith("missing:"):
                continue  # a placeholder written by revision 5.1 for an answer it did not have
            done[r["item_id"]] = r
    return done


def _record(req: Request, resp, binding: str | None = None, effort: str | None = None) -> dict:
    return {
        "item_id": req.item_id,
        "binding": binding,
        "effort": effort,
        "text": resp.text,
        "model": resp.model,
        "usd": resp.usd,
        "stop": resp.stop,
        "max_out": req.max_out,
        "attempt": req.attempt,
    }


def call_record(req: Request, adapter, budget, done: dict, fh) -> dict:
    """The saved record for ``req`` (text, stop, cap, attempt), calling the adapter only if the item
    is not recorded yet."""
    want = adapter_binding(adapter, req)
    if req.item_id in done:
        rec = done[req.item_id]
        if rec.get("binding") != want:  # revision 5.4: never replay a stale or unbound answer
            raise StaleRecord(
                f"{req.item_id}: the saved answer was for another document, prompt, model or setting "
                f"(or was saved before revision 5.4); write to a new output file or a new item id"
            )
        return rec
    resp = adapter.call(req, budget)
    rec = _record(req, resp, want, getattr(adapter, "effort", None))
    if not getattr(adapter, "records", True):
        return rec
    fh.write(json.dumps(rec) + "\n")
    fh.flush()
    done[req.item_id] = rec
    return rec


def _call_or_replay(req: Request, adapter, budget, done: dict, fh) -> str:
    return call_record(req, adapter, budget, done, fh)["text"]


def truncated_items(out_path: Path) -> list[str]:
    """Items whose latest recorded answer was cut off by the cap."""
    return sorted(i for i, r in recorded(out_path).items() if is_truncated(r.get("stop")))


def resend_truncated(reqs: list[Request], adapter, budget, out_path: Path, *, max_items: int) -> dict:
    """Resend only the requests whose latest recorded answer was cut off by the cap. Deliberate and
    capped: nothing is sent if more than ``max_items`` qualify (many cut-off answers mean the cap
    itself is wrong, which is the owner's decision, not a retry). Each resend doubles the previous
    cap up to ``RESEND_CAP_MAX`` and is attempt 2 or 3 (a new call id, so the budget's paid-once
    guard does not block it, and the reservation uses the new cap). Returns what was sent and what
    was left, and why."""
    out_path = Path(out_path)
    done = recorded(out_path)
    todo, left = [], {}
    for r in reqs:
        rec = done.get(r.item_id)
        if rec is None or not is_truncated(rec.get("stop")):
            continue
        prev_cap, prev_try = int(rec.get("max_out") or r.max_out), int(rec.get("attempt") or 1)
        if prev_try >= MAX_ATTEMPTS:
            left[r.item_id] = f"already resent {prev_try - 1} times"
        elif prev_cap >= RESEND_CAP_MAX:
            left[r.item_id] = f"cap already {prev_cap}"
        else:
            new = replace(r, max_out=min(2 * prev_cap, RESEND_CAP_MAX), attempt=prev_try + 1, batch=False)
            todo.append(new)
    if len(todo) > max_items:
        return {
            "sent": [],
            "refused": f"{len(todo)} cut-off answers qualify, more than max_items={max_items}; nothing sent",
            "left": left,
        }
    sent = []
    with out_path.open("a") as fh:
        for r in todo:
            resp = adapter.call(r, budget)
            rec = _record(r, resp, adapter_binding(adapter, r), getattr(adapter, "effort", None))
            if getattr(adapter, "records", True):
                fh.write(json.dumps(rec) + "\n")
                fh.flush()
            sent.append({"item_id": r.item_id, "max_out": r.max_out, "attempt": r.attempt, "stop": resp.stop})
    return {"sent": sent, "left": left}


def x2_request(it: dict, *, system: str, template: str) -> Request:
    return Request("X2", it["item_id"], system, template.replace("{ITEM}", it["text"]), max_out=CAPS["X2"])


def x1_requests(filings: list[tuple], *, system: str, template: str) -> list[Request]:
    out = []
    for item in filings:
        fid, doc, gold = item[:3]
        asks = item[3] if len(item) > 3 else None
        out.append(
            x1_request(fid, doc, [g.field_id for g in gold], system=system, template=template, asks=asks)
        )
    return out


def prefill_batch(reqs: list[Request], batch_runner, budget, out_path: Path, state_path: Path) -> int:
    """Send the requests not yet recorded in ``out_path`` as one batch and append each answer as it
    is read, so ``run_x1`` / ``run_x2`` then score them from the recording. If ``state_path`` holds a
    batch an earlier run submitted but did not collect, that batch is collected instead and nothing
    is sent (no second payment). Revision 5.5: an answer from that batch is recorded only for a
    request that is still the same question (same call id and binding); an answer to a request that
    has since changed is kept apart in ``<state>.superseded.jsonl`` and the changed request stays
    unrecorded, so the next run sends it. Returns how many requests were sent (0 for a collection)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = recorded(out_path)
    todo = [r for r in reqs if r.item_id not in done]
    caps = {r.item_id: (r.max_out, r.attempt) for r in reqs}
    inner = getattr(batch_runner, "inner", batch_runner)
    binds = {r.item_id: adapter_binding(inner, r) for r in reqs}
    resuming = getattr(batch_runner, "open_state", lambda p: None)(state_path) is not None
    if not todo and not resuming:
        return 0
    with out_path.open("a") as fh:

        def sink(item_id, resp):
            if item_id in done:
                return
            cap, attempt = caps.get(item_id, (None, 1))
            rec = {
                "item_id": item_id,
                "binding": binds.get(item_id),
                "effort": getattr(inner, "effort", None),
                "text": resp.text,
                "model": resp.model,
                "usd": resp.usd,
                "stop": resp.stop,
                "max_out": cap,
                "attempt": attempt,
                "batch": True,
            }
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            done[item_id] = rec

        batch_runner.run(todo, budget, state_path, sink=sink)
    gone = getattr(batch_runner, "superseded", None)
    if resuming and gone:
        print(
            f"{len(gone)} answer(s) collected from the earlier batch were for requests that have since "
            f"changed ({', '.join(gone[:5])}); kept in {state_path}.superseded.jsonl, not recorded. "
            "Rerun the same command to send the changed requests."
        )
    return 0 if resuming else len(todo)


def run_x1(
    filings: list[tuple],
    adapter,
    budget: Budget | None,
    out_path: Path,
    *,
    system: str,
    template: str,
    cluster: dict[str, str] | None = None,
) -> dict:
    """filings: (item_id, document text, gold fields[, asks]) per document sent to the model.
    ``cluster`` maps an item to the unit intervals resample (the company, when one company has
    two documents); by default each item is its own cluster."""
    cluster = cluster or {}
    rows = []
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = recorded(out_path)
    with out_path.open("a") as fh:
        for item in filings:
            fid, doc, gold = item[:3]
            asks = item[3] if len(item) > 3 else None
            ids = [g.field_id for g in gold]
            req = x1_request(fid, doc, ids, system=system, template=template, asks=asks)
            rec = call_record(req, adapter, budget, done, fh)
            cut = is_truncated(rec.get("stop"))
            try:
                fields = {} if cut else parse(rec["text"], x1_schema(ids))["fields"]
            except SchemaError:
                fields = {}
            for g in gold:
                scored = {"outcome": "truncated"} if cut else score_field(g, fields.get(g.field_id), doc)
                rows.append(
                    {
                        "filing_id": cluster.get(fid, fid),
                        "item_id": fid,
                        "field_id": g.field_id,
                        "kind": g.kind,
                        "gold_status": g.status,
                        "source": g.source,
                        "verified": g.verified,
                        "doc_kind": _doc_kind(fid),
                        **scored,
                    }
                )
    summary = summarise_x1(rows)
    # The decision rules read tagged (XBRL) and manual fields apart, and tagged fields on releases
    # apart again (the stand-in question); unverified XBRL fields are left out of these groups.
    groups: dict[str, list[dict]] = {}
    for r in rows:
        if r["verified"]:
            groups.setdefault(f"{r['source']}/{r['doc_kind']}", []).append(r)
    summary["by_source_and_document"] = {k: summarise_x1(v) for k, v in sorted(groups.items())}
    # Revision 5.2: the protocol's floors applied in code, per group and field kind, with the
    # conservative bounds; "not_shown" means the sample cannot tell, which is not a pass.
    for g in summary["by_source_and_document"].values():
        g["verdicts"] = x1_verdicts(g)
    summary["unverified_rows"] = sum(not r["verified"] for r in rows)
    return {"rows": rows, "summary": summary}


def _doc_kind(item_id: str) -> str:
    base = item_id.split("#")[0]
    for k in ("periodic", "release"):
        if base.endswith("-" + k):
            return k
    return "document"


def run_x2(
    items: list[dict], adapter, budget: Budget | None, out_path: Path, *, system: str, template: str
) -> dict:
    rows = []
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = recorded(out_path)
    with out_path.open("a") as fh:
        for it in items:
            req = x2_request(it, system=system, template=template)
            rec = call_record(req, adapter, budget, done, fh)
            cut = is_truncated(rec.get("stop"))
            try:
                sev = None if cut else parse(rec["text"], X2_SCHEMA)["severity"]
            except SchemaError:
                sev = None
            rows.append(
                {
                    **{k: it[k] for k in ("item_id", "day", "gold_severity", "rule_flag")},
                    "hard_negative": it.get("hard_negative", False),
                    "pred_severity": sev,
                    "truncated": cut,
                }
            )
    return {"rows": rows, "summary": summarise_x2(rows)}
