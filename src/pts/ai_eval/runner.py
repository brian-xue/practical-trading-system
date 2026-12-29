"""One prompt per item, parse, score. Outputs are saved as JSON lines so scoring can be rerun from
the recording without paying again."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .adapters import Request
from .budget import Budget
from .schemas import X2_SCHEMA, SchemaError, parse, x1_schema
from .scoring import GoldField, score_field, summarise_x1, summarise_x2

PROMPTS = Path(__file__).resolve().parents[3] / "experiments" / "ai"


def load_prompt(exp: str, name: str) -> str:
    return (PROMPTS / exp / "prompts" / name).read_text()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def x1_request(
    item_id: str, doc: str, field_ids: list[str], *, system: str, template: str, batch: bool = False
) -> Request:
    user = template.replace("{FIELDS}", "\n".join(f"- {f}" for f in field_ids)).replace("{DOCUMENT}", doc)
    return Request("X1", item_id, system, user, max_out=1500, batch=batch)


def run_x1(
    filings: list[tuple[str, str, list[GoldField]]],
    adapter,
    budget: Budget | None,
    out_path: Path,
    *,
    system: str,
    template: str,
) -> dict:
    rows = []
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as fh:
        for fid, doc, gold in filings:
            ids = [g.field_id for g in gold]
            resp = adapter.call(x1_request(fid, doc, ids, system=system, template=template), budget)
            fh.write(json.dumps({"item_id": fid, "text": resp.text, "model": resp.model}) + "\n")
            try:
                fields = parse(resp.text, x1_schema(ids))["fields"]
            except SchemaError:
                fields = {}
            for g in gold:
                rows.append(
                    {
                        "filing_id": fid,
                        "field_id": g.field_id,
                        "kind": g.kind,
                        "gold_status": g.status,
                        **score_field(g, fields.get(g.field_id), doc),
                    }
                )
    return {"rows": rows, "summary": summarise_x1(rows)}


def run_x2(
    items: list[dict], adapter, budget: Budget | None, out_path: Path, *, system: str, template: str
) -> dict:
    rows = []
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as fh:
        for it in items:
            req = Request("X2", it["item_id"], system, template.replace("{ITEM}", it["text"]), max_out=300)
            resp = adapter.call(req, budget)
            fh.write(json.dumps({"item_id": it["item_id"], "text": resp.text, "model": resp.model}) + "\n")
            try:
                sev = parse(resp.text, X2_SCHEMA)["severity"]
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
