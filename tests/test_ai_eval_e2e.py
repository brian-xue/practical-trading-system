"""End-to-end tests for X1 and X2 (revision 5.1): fixture filings -> builder -> owner's labels ->
make_gold -> freeze -> loader -> provider adapter with a stubbed transport -> scoring, plus the
spending-ledger guarantees. Nothing here reaches a network: SEC fetches and provider calls are
replaced by in-memory stubs, and the API key is a dummy string."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from pts.ai_eval import adapters
from pts.ai_eval.adapters import LiveCallRefused, TransportError
from pts.ai_eval.budget import Budget, BudgetExceeded
from pts.ai_eval.prices import call_cost
from pts.ai_eval.scoring import GoldField, quote_supports

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / "experiments" / "ai"


def _load(path: Path, name: str):
    sys.path.insert(0, str(path.parent))
    sys.path.insert(0, str(AI))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


X1B = _load(AI / "x1" / "build_dataset.py", "e2e_x1_build")
X1G = _load(AI / "x1" / "make_gold.py", "e2e_x1_gold")
X2B = _load(AI / "x2" / "build_dataset.py", "e2e_x2_build")
X2G = _load(AI / "x2" / "make_gold.py", "e2e_x2_gold")
FRZ = _load(AI / "freeze.py", "e2e_freeze")
RUN = _load(AI / "run.py", "e2e_run")
EDGAR = sys.modules["common_edgar"]

FILLER = "The company operates in a competitive market and its results can vary from period to period. "


# ------------------------------------------------------------------ fixture EDGAR (X1)


def _ten_q(company: str, track_a_late: bool = False) -> str:
    pad = FILLER * 470  # about 45,000 characters before the statements
    tail = FILLER * 130
    late = "<p>We buy cloud services from Microsoft under a multi-year agreement.</p>" if track_a_late else ""
    return f"""<html><body>
<p>FORM 10-Q {company} Inc. For the quarterly period ended March 31, 2026</p>
<p>Table of contents: Condensed Consolidated Statements of Operations page 3</p>
<p>{pad}</p>
<h2>CONDENSED CONSOLIDATED STATEMENTS OF OPERATIONS</h2>
<p>(in thousands, except per share data)</p>
<table><tr><td>Total revenue</td><td>123,456</td><td>110,000</td></tr>
<tr><td>Net income</td><td>12,345</td><td>9,000</td></tr>
<tr><td>Diluted earnings per share</td><td>0.62</td><td>0.45</td></tr></table>
<p>Cash and cash equivalents 45,678</p>
<p>As of April 30, 2026, 19,876,543 shares of common stock were outstanding.</p>
<p>{tail}</p>{late}<p>{FILLER * 40}</p>
</body></html>"""


RELEASE = """<html><body><p>EXHIBIT 99.1 AAA reports first quarter results.</p>
<p>First quarter revenue was $123.5 million, net income was $12.3 million and diluted EPS was $0.62.</p>
<p>AAA raised its full-year revenue outlook to $520 million.</p></body></html>"""


def _facts(acc: str) -> dict:
    def f(val, end, start=None):
        d = {"val": val, "accn": acc, "end": end, "fy": 2026, "fp": "Q1"}
        if start:
            d["start"] = start
        return d

    return {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            f(123_456_000, "2026-03-31", "2026-01-01"),
                            f(110_000_000, "2025-03-31", "2025-01-01"),
                        ]
                    }
                },
                "NetIncomeLoss": {"units": {"USD": [f(12_345_000, "2026-03-31", "2026-01-01")]}},
                "EarningsPerShareDiluted": {"units": {"USD/shares": [f(0.62, "2026-03-31", "2026-01-01")]}},
                # tagged, but not printed in the text sent: must not become "found" gold
                "NetCashProvidedByUsedInOperatingActivities": {
                    "units": {"USD": [f(33_333_000, "2026-03-31", "2026-01-01")]}
                },
                "CashAndCashEquivalentsAtCarryingValue": {"units": {"USD": [f(45_678_000, "2026-03-31")]}},
            },
            "dei": {
                "EntityCommonStockSharesOutstanding": {"units": {"shares": [f(19_876_543, "2026-04-30")]}}
            },
        }
    }


def x1_edgar():
    cos = {"AAA": 1001, "BBB": 1002, "CCC": 1003, "DDD": 1004, "EEE": 1005}
    js, pages = (
        {
            "https://www.sec.gov/files/company_tickers.json": {
                str(i): {"cik_str": c, "ticker": t} for i, (t, c) in enumerate(cos.items())
            }
        },
        {},
    )
    for t, cik in cos.items():
        acc_q, acc_r = f"0000{cik}-26-000010", f"0000{cik}-26-000009"
        forms, dates, accs, docs, items = ["10-Q"], ["2026-05-05"], [acc_q], ["q.htm"], [""]
        if t == "AAA":
            forms += ["8-K"]
            dates += ["2026-05-01"]
            accs += [acc_r]
            docs += ["k.htm"]
            items += ["2.02,9.01"]
            js[X1B.doc_url(f"{cik:010d}", acc_r, "index.json")] = {
                "directory": {"item": [{"name": "k.htm"}, {"name": "ex99-1.htm"}]}
            }
            pages[X1B.doc_url(f"{cik:010d}", acc_r, "ex99-1.htm")] = RELEASE
        js[f"https://data.sec.gov/submissions/CIK{cik:010d}.json"] = {
            "filings": {
                "recent": {
                    "form": forms,
                    "filingDate": dates,
                    "accessionNumber": accs,
                    "primaryDocument": docs,
                    "items": items,
                }
            }
        }
        js[f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"] = _facts(acc_q)
        pages[X1B.doc_url(f"{cik:010d}", acc_q, "q.htm")] = _ten_q(t, track_a_late=(t == "CCC"))
    return js, pages


@pytest.fixture
def x1_data(tmp_path, monkeypatch):
    js, pages = x1_edgar()
    monkeypatch.setattr(X1B, "get_json", lambda u: js[u])
    monkeypatch.setattr(X1B, "get", lambda u, **k: pages[u])
    tick = tmp_path / "tickers.txt"
    tick.write_text("AAA BBB CCC\n# reserve\nDDD EEE\n")
    d = tmp_path / "x1"
    X1B.main(["--tickers", str(tick), "--out", str(d), "--max-chars", "40000", "--target", "3"])
    # The owner's labels and the hand check of XBRL values.
    rows = list(csv.DictReader((d / "labels.csv").open()))
    fill = {
        "largest_customer_share": ("not_stated", "", "", ""),
        "going_concern_language": ("found", "no", "", ""),
        "revenue_guidance_next_period": ("found", "520", "USD_millions", "FY2026_guidance"),
        "guidance_revision": ("found", "raised", "", ""),
    }
    with (d / "labels.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            st, v, u, p = fill[r["field_id"]]
            w.writerow({**r, "status": st, "value": v, "unit": u, "period": p})
    au = list(csv.DictReader((d / "xbrl_audit.csv").open()))
    with (d / "xbrl_audit.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(au[0]))
        w.writeheader()
        for r in au:
            w.writerow({**r, "matches(yes|no)": "yes"})
    rel = list(csv.DictReader((d / "relabel.csv").open()))
    with (d / "relabel.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rel[0]))
        w.writeheader()
        for r in rel:
            st, v, u, p = fill[r["field_id"]]
            if r["field_id"] == "guidance_revision":
                v = "maintained"  # one deliberate disagreement
            w.writerow({**r, "status": st, "value": v, "unit": u, "period": p})
    X1G.main(["--data", str(d)])
    FRZ.main(["--exp", "x1", "--data", str(d)])
    return d


def test_x1_builder_selection_track_a_and_gold(x1_data):
    d = x1_data
    items = json.loads((d / "items.json").read_text())
    skipped = json.loads((d / "skipped.json").read_text())
    # CCC names a Track A company only after character 20,000 of the text sent: still dropped.
    assert {"ticker": "CCC", "reason": "names_track_a"} in skipped
    assert sorted({i["ticker"] for i in items}) == ["AAA", "BBB", "DDD"]  # DDD from the reserve
    assert [i["kind"] for i in items if i["ticker"] == "AAA"] == ["periodic", "release"]
    ccc_text = X1B.select_text(EDGAR.html_to_text(_ten_q("CCC", True)), 40000)[0]
    assert ccc_text.find("Microsoft") > 20000
    for it in items:
        txt = (d / it["file"]).read_text()
        assert len(txt) <= 40000
        if it["kind"] == "periodic":  # the statements start after character 45,000 of the filing
            assert it["cut"] and "123,456" in txt
    gold = json.loads((d / "gold.json").read_text())
    audit = json.loads((d / "gold_audit.json").read_text())
    per = {g["field_id"]: g for g in gold["AAA-2026-05-05-periodic"]}
    assert per["revenue"]["value"] == 123_456_000  # current period, not the prior-year column
    assert per["revenue"]["ask"] == "for the period from 2026-01-01 to 2026-03-31"
    assert per["cash_and_equivalents"]["ask"] == "as of 2026-03-31"
    assert per["fiscal_period"]["value"] == "Q1FY2026"
    assert per["revenue"]["period"] == "Q1FY2026"  # revision 5.4: XBRL gold carries its period
    assert audit["xbrl_without_period"] == []
    assert "operating_cash_flow" not in per  # tagged in XBRL, absent from the text sent
    assert {
        "doc_id": "AAA-2026-05-05-periodic",
        "field_id": "operating_cash_flow",
        "value": 33_333_000,
    } in audit["xbrl_not_in_text_sent"]
    rel = {g["field_id"] for g in gold["AAA-2026-05-05-release"]}
    assert {
        "revenue",
        "net_income",
        "diluted_eps",
        "revenue_guidance_next_period",
        "guidance_revision",
    } <= rel
    assert "cash_and_equivalents" not in rel and "shares_outstanding" not in rel
    assert "segment_with_largest_revenue_change" not in json.dumps(gold)
    ag = audit["label_self_agreement"]
    assert ag["rows"] == 8 and ag["disagreements"] == [["AAA-2026-05-05-release", "guidance_revision"]]
    lock = json.loads((d / "protocol.lock").read_text())["sha256"]
    assert {"gold.json", "items.json", "docs/", "protocol", "scoring"} <= set(lock)


def test_freeze_notices_an_edited_document(x1_data):
    assert FRZ.verify("x1", x1_data) == []
    p = x1_data / "docs" / "BBB-2026-05-05-periodic.txt"
    p.write_text(p.read_text() + " edited")
    assert FRZ.verify("x1", x1_data) == ["docs/"]


def test_make_gold_refuses_blank_labels_and_flags_failed_xbrl_check(x1_data):
    d = x1_data
    rows = list(csv.DictReader((d / "xbrl_audit.csv").open()))
    rows[0]["matches(yes|no)"] = "no"
    with (d / "xbrl_audit.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    X1G.main(["--data", str(d)])
    bad = rows[0]["field_id"]
    gold = json.loads((d / "gold.json").read_text())
    assert all(not g["verified"] for v in gold.values() for g in v if g["field_id"] == bad)
    assert json.loads((d / "gold_audit.json").read_text())["xbrl_unverified_fields"] == [bad]
    lab = (d / "labels.csv").read_text().splitlines()
    (d / "labels.csv").write_text("\n".join([lab[0], lab[1].replace("not_stated", ""), *lab[2:]]))
    with pytest.raises(SystemExit, match="blank"):
        X1G.main(["--data", str(d)])


# ------------------------------------------------------------------ stub providers


def _gold_answer(user: str, gold_by_doc: dict, docs: dict) -> str:
    did = next(k for k, t in docs.items() if t in user)
    fields = {}
    for g in gold_by_doc[did]:
        if g["status"] == "not_stated":
            fields[g["field_id"]] = {
                "status": "not_stated",
                "value": None,
                "unit": None,
                "period": None,
                "quote": None,
            }
        else:
            rec = {"status": "found", "value": g["value"], "unit": g["unit"], "period": g["period"]}
            gf = GoldField(**{k: g[k] for k in ("field_id", "kind", "status", "value", "unit", "period")})
            lines = [ln.strip() for ln in docs[did].splitlines() if ln.strip()]
            quote = next((ln for ln in lines if quote_supports(gf, {**rec, "quote": ln})[0]), docs[did][:40])
            fields[g["field_id"]] = {**rec, "quote": quote}
    return json.dumps({"fields": fields})


class Stub:
    """Plays one provider. ``fail`` maps a call number to an exception raised instead of answering."""

    def __init__(self, provider: str, answer, fail=None, served=None):
        self.provider, self.answer, self.fail = provider, answer, fail or {}
        self.served = served  # the model name the API reports back (None: a dated snapshot of the one asked)
        self.calls, self.batches = [], {}

    def _served(self, asked: str) -> str:
        return self.served or f"{asked}-2026-11-01"

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, body))
        n = len(self.calls)
        if n in self.fail:
            raise self.fail[n]
        assert "test-key" in json.dumps(headers)  # the key goes in a header, never in the body
        if self.provider == "anthropic" and url.endswith("/v1/messages"):
            text = self.answer(body["system"], body["messages"][0]["content"])
            return json.dumps(
                {
                    "model": self._served(body["model"]),
                    "content": [{"type": "text", "text": text}],
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 9000, "output_tokens": 400},
                }
            )
        if self.provider == "anthropic" and url.endswith("/batches") and method == "POST":
            self.batches["b1"] = body["requests"]
            return json.dumps({"id": "b1", "processing_status": "in_progress"})
        if self.provider == "anthropic" and url.endswith("/batches/b1"):
            ended = sum(1 for c in self.calls if c[1].endswith("/batches/b1")) >= 2
            return json.dumps(
                {
                    "id": "b1",
                    "processing_status": "ended" if ended else "in_progress",
                    "results_url": "https://api.anthropic.com/v1/messages/batches/b1/results",
                }
            )
        if self.provider == "anthropic" and url.endswith("/b1/results"):
            lines = []
            for r in self.batches["b1"]:
                p = r["params"]
                msg = {
                    "model": self._served(p["model"]),
                    "content": [
                        {"type": "text", "text": self.answer(p["system"], p["messages"][0]["content"])}
                    ],
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 1500, "output_tokens": 120},
                }
                lines.append(
                    json.dumps({"custom_id": r["custom_id"], "result": {"type": "succeeded", "message": msg}})
                )
            return "\n".join(lines)
        if self.provider == "openai":
            text = self.answer(body["instructions"], body["input"])
            return json.dumps(
                {
                    "model": self._served(body["model"]),
                    "status": "completed",
                    "output": [
                        {"type": "reasoning", "summary": []},
                        {"type": "message", "content": [{"type": "output_text", "text": text}]},
                    ],
                    "usage": {
                        "input_tokens": 9000,
                        "input_tokens_details": {"cached_tokens": 1000},
                        "output_tokens": 500,
                    },
                }
            )
        if self.provider == "google":
            text = self.answer(
                body["systemInstruction"]["parts"][0]["text"], body["contents"][0]["parts"][0]["text"]
            )
            return json.dumps(
                {
                    "modelVersion": self._served(url.split("/models/")[1].split(":")[0]),
                    "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
                    "usageMetadata": {
                        "promptTokenCount": 9000,
                        "candidatesTokenCount": 400,
                        "thoughtsTokenCount": 300,
                    },
                }
            )
        raise AssertionError(f"unexpected request {method} {url}")


@pytest.fixture
def paid_env(tmp_path, monkeypatch):
    monkeypatch.setenv("PTS_AI_EVAL_ALLOW_PAID", "1")
    monkeypatch.setenv("PTS_AI_LEDGER", str(tmp_path / "ledger.jsonl"))
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.setenv(k, "test-key-not-real")
    monkeypatch.setattr(adapters, "SLEEP", lambda s: None)
    return tmp_path / "ledger.jsonl"


def _ledger(path: Path) -> list[dict]:
    """Ledger lines that carry money. Revision 5.4 adds a zero-dollar `dispatched` marker after each
    reservation; it changes no amount, so these tests leave it out."""
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    return [r for r in rows if not r.get("dispatched")]


def _x1_answerer(d: Path):
    gold = json.loads((d / "gold.json").read_text())
    docs = {i["doc_id"]: (d / i["file"]).read_text() for i in json.loads((d / "items.json").read_text())}
    return lambda system, user: _gold_answer(user, gold, docs)


@pytest.mark.parametrize(
    "provider,model",
    [("anthropic", "claude-haiku-5-5"), ("openai", "gpt-6-luna"), ("google", "gemini-3.5-flash-lite")],
)
def test_x1_end_to_end_with_each_provider(x1_data, paid_env, tmp_path, monkeypatch, provider, model):
    stub = Stub(provider, _x1_answerer(x1_data))
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    out = tmp_path / "out"
    args = [
        "--exp",
        "x1",
        "--data",
        str(x1_data),
        "--adapter",
        provider,
        "--model",
        model,
        "--month-cap-usd",
        "10",
        "--cap-usd",
        "1",
        "--live",
        "--out",
        str(out),
    ]
    res = RUN.main(args)
    n_docs = len(json.loads((x1_data / "items.json").read_text()))
    assert len(stub.calls) == n_docs
    s = res["summary"]
    assert s["numeric"]["accuracy_found"][0] == 1.0
    assert s["numeric"]["n_filings"] == 3  # clustered by company, not by document
    assert s["period"]["accuracy_found"][0] == 1.0
    assert s["qualitative"]["accuracy_found"][0] == 1.0
    assert s["numeric"]["hallucination_rate_absent"][0] == 0.0  # largest_customer_share is not_stated
    assert s["filings_all_correct"] == 1.0
    led = _ledger(paid_env)
    assert sum(r["usd"] for r in led) == pytest.approx(
        sum(r["usd_actual"] for r in led if r.get("reconcile"))
    )
    if provider == "openai":  # cached tokens are split out of input_tokens before pricing
        assert led[1]["usd_actual"] == pytest.approx(call_cost(model, 8000, 500, cache_read=1000), abs=1e-6)
    if provider == "google":  # thinking tokens are billed as output
        assert led[1]["usd_actual"] == pytest.approx(call_cost(model, 9000, 700), abs=1e-6)
    settled = [r for r in led if r.get("reconcile")]
    assert all(r["model_returned"].startswith(model) and "model_mismatch" not in r for r in settled)
    # A rerun scores from the recording and sends nothing.
    RUN.main(args)
    assert len(stub.calls) == n_docs


def test_x1_mock_and_xbrl_floor_on_real_layout(x1_data, tmp_path):
    res = RUN.main(
        ["--exp", "x1", "--data", str(x1_data), "--adapter", "mock-perfect", "--out", str(tmp_path / "o")]
    )
    assert res["summary"]["numeric"]["accuracy_found"][0] == 1.0
    groups = res["summary"]["by_source_and_document"]
    assert {"xbrl/periodic", "manual/periodic", "manual/release"} <= set(groups)
    assert res["summary"]["unverified_rows"] == 0


def test_unverified_xbrl_field_is_left_out_of_decision_groups(x1_data, tmp_path):
    d = x1_data
    rows = list(csv.DictReader((d / "xbrl_audit.csv").open()))
    rows[0]["matches(yes|no)"] = "no"
    with (d / "xbrl_audit.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    X1G.main(["--data", str(d)])
    res = RUN.main(
        ["--exp", "x1", "--data", str(d), "--adapter", "mock-perfect", "--out", str(tmp_path / "o")]
    )
    bad = rows[0]["field_id"]
    n_bad = sum(r["field_id"] == bad for r in res["rows"])
    assert n_bad > 0 and res["summary"]["unverified_rows"] == n_bad
    kept = sum(
        v["numeric"]["n_fields"] for v in res["summary"]["by_source_and_document"].values() if "numeric" in v
    )
    assert kept == sum(r["kind"] == "numeric" for r in res["rows"]) - n_bad


def test_timeout_keeps_the_worst_case_and_blocks_a_silent_repeat(x1_data, paid_env, tmp_path, monkeypatch):
    stub = Stub("anthropic", _x1_answerer(x1_data), fail={1: TransportError(None, "timed out")})
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    args = [
        "--exp",
        "x1",
        "--data",
        str(x1_data),
        "--adapter",
        "anthropic",
        "--model",
        "claude-sonnet-5-6",
        "--month-cap-usd",
        "10",
        "--live",
        "--out",
        str(tmp_path / "out"),
    ]
    with pytest.raises(TransportError):
        RUN.main(args)
    led = _ledger(paid_env)
    assert led[0]["pending"] and led[1]["uncertain"]
    held = led[0]["usd"]
    assert held > 0 and sum(r["usd"] for r in led) == pytest.approx(held)
    assert Budget(10, paid_env).spent_usd == pytest.approx(held)  # a restart still counts it
    with pytest.raises(LiveCallRefused, match="already on the ledger"):
        RUN.main(args)
    RUN.main([*args, "--retry-uncertain"])  # the owner's explicit choice
    assert Budget(10, paid_env).spent_usd > held  # the first worst case stays counted


def test_refused_request_is_refunded(x1_data, paid_env, tmp_path, monkeypatch):
    stub = Stub("anthropic", _x1_answerer(x1_data), fail={1: TransportError(400, "bad request")})
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    with pytest.raises(TransportError):
        RUN.main(
            [
                "--exp",
                "x1",
                "--data",
                str(x1_data),
                "--adapter",
                "anthropic",
                "--model",
                "claude-haiku-5-5",
                "--month-cap-usd",
                "10",
                "--live",
                "--out",
                str(tmp_path / "o"),
            ]
        )
    led = _ledger(paid_env)
    assert led[0]["pending"] and led[1]["refused"] and sum(r["usd"] for r in led) == pytest.approx(0)


def test_paid_run_refuses_without_lock_cap_or_matching_provider(x1_data, paid_env, tmp_path):
    base = ["--exp", "x1", "--data", str(x1_data), "--live", "--out", str(tmp_path / "o")]
    with pytest.raises(SystemExit, match="month-cap"):
        RUN.main([*base, "--adapter", "anthropic", "--model", "claude-haiku-5-5"])
    with pytest.raises(SystemExit, match="not openai"):
        RUN.main([*base, "--adapter", "openai", "--model", "claude-haiku-5-5", "--month-cap-usd", "1"])
    with pytest.raises(SystemExit, match="Anthropic only"):
        RUN.main(
            [*base, "--adapter", "google", "--model", "gemini-3.8-flash", "--batch", "--month-cap-usd", "1"]
        )
    (x1_data / "protocol.lock").unlink()
    with pytest.raises(SystemExit, match="not sealed"):
        RUN.main([*base, "--adapter", "anthropic", "--model", "claude-haiku-5-5", "--month-cap-usd", "1"])


# ------------------------------------------------------------------ X2


def _prices(path: Path, move_day: str):
    from datetime import date, timedelta

    rows, px = [], {"SPY": 100.0, "AAA": 50.0, "BBB": 20.0}
    d0 = date(2025, 1, 1)
    for i in range(420):
        s = (d0 + timedelta(days=i)).isoformat()
        sign = 1 if i % 2 else -1
        px["SPY"] *= 1 + 0.003 * sign
        px["AAA"] *= (1 + 0.004 * sign) * (0.85 if s == move_day else 1.0)
        px["BBB"] *= 1 + 0.005 * sign
        rows += [(s, k, round(v, 6)) for k, v in px.items()]
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["session", "symbol", "close"])
        w.writerows(rows)


def x2_edgar():
    cos = {"AAA": 2001, "BBB": 2002}
    filings = {
        "AAA": [
            (
                "8-K",
                "2025-12-09",
                "a1",
                "2.02",
                "AAA announces that a lender granted a temporary waiver "
                "and that bookings are tracking well below the level assumed in the outlook.",
            ),
            ("8-K", "2025-03-05", "a2", "7.01", "AAA will present at an investor conference."),
        ],
        "BBB": [
            (
                "8-K",
                "2025-12-01",
                "b1",
                "5.02",
                "BBB announces the planned retirement of its CFO, "
                "effective at year end, as previously disclosed.",
            ),
            ("8-K", "2025-12-15", "b2", "8.01", "BBB declares its regular quarterly dividend."),
        ],
    }
    js = {
        "https://www.sec.gov/files/company_tickers.json": {
            str(i): {"cik_str": c, "ticker": t} for i, (t, c) in enumerate(cos.items())
        }
    }
    pages = {}
    for t, cik in cos.items():
        f = filings[t]
        js[f"https://data.sec.gov/submissions/CIK{cik:010d}.json"] = {
            "filings": {
                "recent": {
                    "form": [x[0] for x in f],
                    "filingDate": [x[1] for x in f],
                    "accessionNumber": [x[2] for x in f],
                    "primaryDocument": ["d.htm"] * len(f),
                    "items": [x[3] for x in f],
                }
            }
        }
        for x in f:
            pages[f"https://www.sec.gov/Archives/edgar/data/{cik}/{x[2]}/d.htm"] = f"<p>{x[4]}</p>"
    return js, pages


@pytest.fixture
def x2_data(tmp_path, monkeypatch):
    js, pages = x2_edgar()
    monkeypatch.setattr(X2B, "get_json", lambda u: js[u])
    monkeypatch.setattr(X2B, "get", lambda u, **k: pages[u])
    tick = tmp_path / "t.txt"
    tick.write_text("AAA BBB\n")
    _prices(tmp_path / "closes.csv", "2025-12-10")
    d = tmp_path / "x2"
    X2B.main(["--tickers", str(tick), "--prices", str(tmp_path / "closes.csv"), "--out", str(d)])
    sev = {"AAA-a1": "3", "BBB-b1": "0", "BBB-b2": "0"}  # the dev item AAA-a2 is left blank on purpose
    rows = list(csv.DictReader((d / "labels.csv").open()))
    with (d / "labels.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({**r, "severity(0-3)": sev.get(r["item_id"], "")})
    X2G.main(["--data", str(d)])
    FRZ.main(["--exp", "x2", "--data", str(d)])
    return d


def test_x2_builder_anchor_split_and_gold(x2_data):
    items = {
        json.loads(x)["item_id"]: json.loads(x) for x in (x2_data / "items.jsonl").read_text().splitlines()
    }
    # Filed the session before the move: anchored (revision 5 never anchored this case).
    assert items["AAA-a1"]["source"] == "anchor" and items["AAA-a1"]["split"] == "heldout"
    assert items["AAA-a2"]["split"] == "dev"  # 2025-03-05 is inside the protocol's 2025-01-01 start
    gold = json.loads((x2_data / "gold.json").read_text())
    assert "AAA-a2" not in gold
    assert gold["BBB-b1"]["hard_negative"] is True  # rule flags item 5.02, no move, labelled 0
    assert gold["BBB-b2"]["hard_negative"] is False
    assert "rules" in json.loads((x2_data / "protocol.lock").read_text())["sha256"]


def test_x2_heldout_label_is_required(x2_data):
    rows = list(csv.DictReader((x2_data / "labels.csv").open()))
    with (x2_data / "labels.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({**r, "severity(0-3)": "" if r["item_id"] == "BBB-b2" else r["severity(0-3)"]})
    with pytest.raises(SystemExit, match="held-out"):
        X2G.main(["--data", str(x2_data)])


def test_x2_rule_baseline_uses_the_real_items(x2_data, tmp_path):
    res = RUN.main(
        ["--exp", "x2", "--data", str(x2_data), "--adapter", "regex", "--out", str(tmp_path / "o")]
    )
    s = res["summary"]
    assert s["n_items"] == 3  # the three held-out items, not synthetic ones
    assert s["critical_recall_rules"][0] == 1.0 and s["false_positive_rate_hard_negatives"][0] == 1.0


def _x2_answerer(d: Path):
    gold = json.loads((d / "gold.json").read_text())
    texts = {
        json.loads(x)["item_id"]: json.loads(x)["text"] for x in (d / "items.jsonl").read_text().splitlines()
    }

    def ans(system, user):
        iid = next(k for k, t in texts.items() if t in user)
        return json.dumps({"severity": gold[iid]["severity"], "category": "x", "reason": "x", "quote": None})

    return ans


def test_x2_anthropic_batch_end_to_end(x2_data, paid_env, tmp_path, monkeypatch):
    stub = Stub("anthropic", _x2_answerer(x2_data))
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    args = [
        "--exp",
        "x2",
        "--data",
        str(x2_data),
        "--adapter",
        "anthropic",
        "--model",
        "claude-haiku-5-5",
        "--batch",
        "--month-cap-usd",
        "10",
        "--live",
        "--out",
        str(tmp_path / "out"),
    ]
    res = RUN.main(args)
    s = res["summary"]
    assert s["critical_recall_model"][0] == 1.0 and "missing_batch_results" not in s
    led = _ledger(paid_env)
    settled = [r for r in led if r.get("reconcile")]
    assert len(settled) == 3 and all(r["batch"] for r in settled)
    assert settled[0]["usd_actual"] == pytest.approx(
        call_cost("claude-haiku-5-5", 1500, 120, batch=True), abs=1e-7
    )
    n = len(stub.calls)
    RUN.main(args)
    assert len(stub.calls) == n  # nothing resent


def test_monthly_cap_spans_experiments(x1_data, x2_data, paid_env, tmp_path, monkeypatch):
    monkeypatch.setattr(adapters, "TRANSPORT", Stub("anthropic", _x1_answerer(x1_data)))
    RUN.main(
        [
            "--exp",
            "x1",
            "--data",
            str(x1_data),
            "--adapter",
            "anthropic",
            "--model",
            "claude-sonnet-5-6",
            "--month-cap-usd",
            "1",
            "--live",
            "--out",
            str(tmp_path / "a"),
        ]
    )
    spent = Budget(1, paid_env).spent_usd
    assert spent > 0
    monkeypatch.setattr(adapters, "TRANSPORT", Stub("anthropic", _x2_answerer(x2_data)))
    # A different experiment and output folder, same month. Revision 5.4 (second review): the stop
    # at the cap is one line, not a traceback.
    with pytest.raises(SystemExit, match=r"^stopped at the cap: call .* left under the caps"):
        RUN.main(
            [
                "--exp",
                "x2",
                "--data",
                str(x2_data),
                "--adapter",
                "anthropic",
                "--model",
                "claude-opus-5-6",
                "--month-cap-usd",
                f"{spent + 0.001:.4f}",
                "--live",
                "--out",
                str(tmp_path / "b"),
            ]
        )


# ------------------------------------------------------------------ small pieces


def test_value_in_text_renderings():
    t = "Total revenue 123,456 | revenue was $123.5 million | EPS 0.62 | loss of (4,321)"
    assert X1B.value_in_text(123_456_000, "revenue", t)
    assert X1B.value_in_text(0.62, "diluted_eps", t)
    assert X1B.value_in_text(-4_321_000, "net_income", t)
    assert not X1B.value_in_text(33_333_000, "operating_cash_flow", t)
    assert not X1B.value_in_text(12_000_000_000, "revenue", "12 months ended")  # no bare "12" match
    assert X1B.value_in_text(12_000_000_000, "revenue", "revenue of $12 billion")


def test_select_text_keeps_the_statements():
    text = (
        "Contents: statements of operations 3\n"
        + "x" * 50_000
        + "\nSTATEMENTS OF OPERATIONS\nrev 1\n"
        + "y" * 9000
    )
    out, cut = X1B.select_text(text, 12_000)
    assert cut and len(out) <= 12_000 and "STATEMENTS OF OPERATIONS\nrev 1" in out
    assert X1B.select_text("short", 100) == ("short", False)


def test_ledger_month_and_run_caps(tmp_path):
    led = tmp_path / "l.jsonl"
    old = {"ts": "2026-11-15T00:00:00Z", "call_id": "old", "task": "X1", "usd": 9.0}
    led.write_text(json.dumps(old) + "\n")
    b = Budget(cap_usd=10, log_path=led, run_cap_usd=0.5)
    assert b.spent_usd == 0.0  # last month's spend does not count against this month
    b.reserve("c1", "X1", 0.4)
    b.dispatch("c1", "X1")
    with pytest.raises(BudgetExceeded):
        b.reserve("c2", "X1", 0.2)  # run cap: 0.4 pending + 0.2 > 0.5
    b.settle("c1", "X1", {"usd": 0.1})
    assert b.spent_usd == pytest.approx(0.1) and b.already_paid("c1")
    b2 = Budget(cap_usd=10, log_path=led)
    assert b2.spent_usd == pytest.approx(0.1) and b2.already_paid("c1")
    assert b2.already_paid("old")  # a call paid last month is still never paid twice


# ------------------------------------------------------------------ X6 generation


def test_x6_paid_generation_with_stubs(tmp_path, paid_env, monkeypatch):
    mk = _load(AI / "x6" / "make_summaries_and_quiz.py", "e2e_x6_make")
    docs = [
        {"ticker": "AAA", "filing": "10q", "condition": "ai"},
        {"ticker": "BBB", "filing": "10q", "condition": "plain"},
    ]
    (tmp_path / "assignment.json").write_text(json.dumps({"documents": docs}))
    (tmp_path / "docs").mkdir()
    lines = [f"Line {i}: revenue item {i} was ${i}.0 million." for i in range(1, 15)]
    for x in docs:
        (tmp_path / "docs" / f"{x['ticker']}-10q.txt").write_text("\n".join(lines))
    n = {"quiz": 0}

    def answer(system, user):
        if "summarise" in system:
            return json.dumps({"summary": "Revenue rose."})
        n["quiz"] += 1
        good = n["quiz"] > 1  # the first quiz has made-up quotes and must be regenerated
        qs = [
            {"text": f"q{i}", "answer": f"{i}.0", "quote": lines[i - 1] if good else "not in the filing"}
            for i in range(1, 11)
        ]
        return json.dumps({"questions": qs, "risks": [{"text": "r", "quote": ln} for ln in lines[10:13]]})

    class Two:
        def __init__(self):
            self.a, self.o = Stub("anthropic", answer), Stub("openai", answer)

        def __call__(self, method, url, headers, body):
            return (self.a if "anthropic" in url else self.o)(method, url, headers, body)

    two = Two()
    monkeypatch.setattr(adapters, "TRANSPORT", two)
    args = ["--data", str(tmp_path), "--live", "--month-cap-usd", "5"]
    with pytest.raises(SystemExit, match="different provider"):
        mk.main([*args, "--quiz-model", "claude-haiku-5-5"])
    mk.main(args)
    quiz = json.loads((tmp_path / "quiz.json").read_text())
    assert [q["id"] for q in quiz["AAA-10q"]["questions"]] == [f"Q{i}" for i in range(1, 11)]
    assert (tmp_path / "summaries" / "AAA-10q.txt").read_text() == "Revenue rose."
    assert not (tmp_path / "summaries" / "BBB-10q.txt").exists()
    assert len(two.a.calls) == 1 and len(two.o.calls) == 3  # one regeneration for the first quiz
    mk.main(args)  # rerun replays the recorded answers
    assert len(two.a.calls) == 1 and len(two.o.calls) == 3


def test_x1_repeat_share_measures_run_to_run_agreement(x1_data, paid_env, tmp_path, monkeypatch):
    stub = Stub("anthropic", _x1_answerer(x1_data))
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    res = RUN.main(
        [
            "--exp",
            "x1",
            "--data",
            str(x1_data),
            "--adapter",
            "anthropic",
            "--model",
            "claude-haiku-5-5",
            "--month-cap-usd",
            "10",
            "--live",
            "--repeat-share",
            "0.5",
            "--out",
            str(tmp_path / "o"),
        ]
    )
    n_docs = len(json.loads((x1_data / "items.json").read_text()))
    assert len(stub.calls) == n_docs + round(n_docs * 0.5)
    rr = res["summary"]["run_to_run"]
    assert rr["agreement"] == 1.0 and rr["eligible_pairs"] > 0
    assert res["summary"]["numeric"]["n_filings"] == 3  # repeats are scored apart, not pooled


def test_a_routed_model_name_is_flagged_on_the_ledger(x1_data, paid_env, tmp_path, monkeypatch):
    stub = Stub("google", _x1_answerer(x1_data), served="gemini-3.8-flash")
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    RUN.main(
        [
            *(
                "--exp",
                "x1",
                "--data",
                str(x1_data),
                "--adapter",
                "google",
                "--model",
                "gemini-3.5-flash-lite",
            ),
            *("--month-cap-usd", "10", "--cap-usd", "1", "--live", "--out", str(tmp_path / "o")),
        ]
    )
    settled = [r for r in _ledger(paid_env) if r.get("reconcile")]
    assert settled and all(r["model_mismatch"] and r["model_returned"] == "gemini-3.8-flash" for r in settled)
    assert adapters.model_check("gemini-3.5-flash-lite", "models/gemini-3.5-flash-lite") == {
        "model_returned": "gemini-3.5-flash-lite"
    }
