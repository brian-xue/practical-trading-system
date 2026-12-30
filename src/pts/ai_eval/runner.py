"""One prompt per item, parse, score. Outputs are saved as JSON lines so scoring can be rerun from
the recording without paying again.

Revision 5.1: the output file is appended to, never truncated. An item already recorded in it is
scored from the recording and not sent again, so a rerun after a crash pays only for what is
missing. A deliberate repeat of an item needs a new item id (for example ``ITEM#r2``)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .adapters import Request
from .budget import Budget
from .schemas import X2_SCHEMA, SchemaError, parse, x1_schema
from .scoring import score_field, summarise_x1, summarise_x2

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
    return Request("X1", item_id, system, user, max_out=1500, batch=batch)


def recorded(out_path: Path) -> dict[str, dict]:
    """Outputs already saved in ``out_path`` (item_id -> record); later lines win."""
    out_path = Path(out_path)
    if not out_path.exists():
        return {}
    done = {}
    for line in out_path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            done[r["item_id"]] = r
    return done


def _call_or_replay(req: Request, adapter, budget, done: dict, fh) -> str:
    if req.item_id in done:
        return done[req.item_id]["text"]
    resp = adapter.call(req, budget)
    rec = {"item_id": req.item_id, "text": resp.text, "model": resp.model, "usd": resp.usd}
    fh.write(json.dumps(rec) + "\n")
    fh.flush()
    done[req.item_id] = rec
    return resp.text


def x2_request(it: dict, *, system: str, template: str) -> Request:
    return Request("X2", it["item_id"], system, template.replace("{ITEM}", it["text"]), max_out=300)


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
    """Send the requests not yet recorded in ``out_path`` as one batch and append the answers, so
    ``run_x1`` / ``run_x2`` then score them from the recording. Returns how many were sent."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = recorded(out_path)
    todo = [r for r in reqs if r.item_id not in done]
    if not todo:
        return 0
    got = batch_runner.run(todo, budget, state_path)
    with out_path.open("a") as fh:
        for r in todo:
            if r.item_id in got:
                resp = got[r.item_id]
                fh.write(
                    json.dumps(
                        {
                            "item_id": r.item_id,
                            "text": resp.text,
                            "model": resp.model,
                            "usd": resp.usd,
                            "batch": True,
                        }
                    )
                    + "\n"
                )
    return len(todo)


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
            text = _call_or_replay(req, adapter, budget, done, fh)
            try:
                fields = parse(text, x1_schema(ids))["fields"]
            except SchemaError:
                fields = {}
            for g in gold:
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
                        **score_field(g, fields.get(g.field_id), doc),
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
            text = _call_or_replay(req, adapter, budget, done, fh)
            try:
                sev = parse(text, X2_SCHEMA)["severity"]
            except SchemaError:
                sev = None
            rows.append(
                {
                    **{k: it[k] for k in ("item_id", "day", "gold_severity", "rule_flag")},
                    "hard_negative": it.get("hard_negative", False),
                    "pred_severity": sev,
                }
            )
    return {"rows": rows, "summary": summarise_x2(rows)}
