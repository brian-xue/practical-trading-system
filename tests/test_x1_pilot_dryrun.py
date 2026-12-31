"""Revision 5.5: an offline end-to-end dry run of the X1 pilot, command by command as PILOT.md §9 lists
them: sample selection, dataset construction from (fake) EDGAR, labelling, gold, the built-sample
check, case tags, the flagship subset, sealing, the free mock runs, the paid path with stubbed
provider endpoints (an Anthropic batch interrupted and then recovered, and a Gemini run), and the
comparison report. No network: sockets are blocked and every HTTP call goes to a stub.

The fake EDGAR filings carry the cases the real pilot looks for: prior-year comparatives tagged
under another concept, non-calendar fiscal years, year-to-date cash flow and going-concern
language."""

from __future__ import annotations

import csv
import importlib.util
import json
import random
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "experiments" / "ai" / "x1_pilot"
for p in (ROOT / "src", PILOT, PILOT.parent, PILOT.parent / "x1"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pts.ai_eval.adapters as api  # noqa: E402
from pts.ai_eval.datasets import load_x1  # noqa: E402
from pts.ai_eval.runner import load_prompt, x1_requests  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sel = _load(PILOT / "select_sample.py", "x1_dry_select")
tags = _load(PILOT / "tag_cases.py", "x1_dry_tags")
sub = _load(PILOT / "make_subset.py", "x1_dry_subset")
cmp_ = _load(PILOT / "compare.py", "x1_dry_compare")
bd = _load(PILOT.parent / "x1" / "build_dataset.py", "x1_dry_build")
gold_mod = _load(PILOT.parent / "x1" / "make_gold.py", "x1_dry_make_gold")
frz = _load(PILOT.parent / "freeze.py", "x1_dry_freeze")
run = _load(PILOT.parent / "run.py", "x1_dry_run")

END = "2026-03-31"


# ---------------------------------------------------------------- fake SEC data


def _fake_world():
    pool = sel.read_pool(PILOT / "pool.txt")
    gc = [
        {
            "ticker": f"GC{k}",
            "cik": f"{900000 + k:010d}",
            "accession": f"0000000000-26-{k:06d}",
            "form": "10-Q",
            "filed": "2026-05-15",
        }
        for k in range(8)
    ]
    sics = ["3674", "7372", "6311", "2834", "1311", "3560", "4911", "5961"]
    meta = {}
    for i, (t, _f) in enumerate(pool):
        meta[t] = {
            "cik": f"{1000 + i:010d}",
            "sic": sics[i % 8],
            "fiscal_year_end": "0630" if i % 3 == 0 else "1231",
        }
    for j, r in enumerate(gc):
        meta[r["ticker"]] = {"cik": r["cik"], "sic": "2834" if j % 4 else "6770", "fiscal_year_end": "1231"}
    # GC1W is a warrant of GC1's issuer: same CIK, same filing. It must be counted once.
    gc.insert(2, dict(gc[1], ticker="GC1W"))
    meta["GC1W"] = dict(meta["GC1"])
    return pool, gc, meta


def _company(t: str, m: dict, k: int, ambiguous: bool = False) -> dict:
    """A 10-Q for the quarter ending END, with its facts and its text (amounts in thousands)."""
    june = m["fiscal_year_end"] == "0630"
    fy, fp = (2026, "Q3") if june else (2026, "Q1")
    ytd_start = "2025-07-01" if june else "2026-01-01"
    rev = 1_200_000 + 7_919 * k  # thousands
    ni = 80_000 + 311 * k
    ocf = 150_000 + 523 * k
    cash = 400_000 + 97 * k
    debt = 900_000 + 61 * k
    shares = 45_000_000 + 1_009 * k
    eps = round(1.10 + 0.01 * k, 2)
    gc_text = k >= 100
    acc = m["accession"]

    def f(start, end, val, fyv=fy, fpv=fp):
        return {"start": start, "end": end, "val": val, "accn": acc, "fy": fyv, "fp": fpv, "form": "10-Q"}

    def inst(end, val):
        return {"end": end, "val": val, "accn": acc, "fy": fy, "fp": fp, "form": "10-Q"}

    facts = {
        "us-gaap": {
            # this quarter under one concept, last year's comparative under another (the rev 5.4 defect)
            "RevenueFromContractWithCustomerExcludingAssessedTax": {
                "units": {"USD": [f("2026-01-01", END, rev * 1000)]}
            },
            "Revenues": {
                "units": {
                    "USD": [f("2025-01-01", "2025-03-31", (rev - 50_000) * 1000)]
                    # one company also tags a second, different current revenue: ambiguous, left out
                    + ([f("2026-01-01", END, (rev + 1) * 1000)] if ambiguous else [])
                }
            },
            "NetIncomeLoss": {
                "units": {"USD": [f("2026-01-01", END, ni * 1000), f("2025-01-01", "2025-03-31", ni * 900)]}
            },
            "EarningsPerShareDiluted": {"units": {"USD/shares": [f("2026-01-01", END, eps)]}},
            "NetCashProvidedByUsedInOperatingActivities": {
                "units": {"USD": [f(ytd_start, END, ocf * 1000), f("2025-01-01", "2025-03-31", ocf * 800)]}
            },
            "CashAndCashEquivalentsAtCarryingValue": {
                "units": {"USD": [inst(END, cash * 1000), inst("2025-12-31", cash * 700)]}
            },
            "LongTermDebtNoncurrent": {"units": {"USD": [inst(END, debt * 1000)]}},
        },
        "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [inst("2026-04-30", shares)]}}},
    }
    period = f"three months ended March 31, 2026 (fiscal {fp} {fy})"
    text = "\n".join(
        [
            f"{t} Holdings, Inc. Quarterly report on Form 10-Q for the {period}.",
            "Condensed consolidated statements of operations (in thousands, except per share amounts)",
            f"Total revenues {rev:,} {rev - 50_000:,}",
            f"Net income {ni:,} {round(ni * 0.9):,}",
            f"Diluted earnings per share {eps:.2f}",
            f"Net cash provided by operating activities {ocf:,}",
            f"Cash and cash equivalents {cash:,}",
            f"Long-term debt, noncurrent {debt:,}",
            f"As of April 30, 2026, there were {shares:,} shares of common stock outstanding.",
            (
                "These conditions raise substantial doubt about our ability to continue as a going concern."
                if gc_text
                else "Management believes existing cash is sufficient for at least the next twelve months."
            ),
        ]
    )
    return {"facts": facts, "text": text, "gc": gc_text, "fy": fy, "fp": fp}


class _Edgar:
    def __init__(self, picks: dict[str, str], meta: dict, ambiguous: str = ""):
        self.by_cik, self.tmap = {}, {}
        for k, (t, acc) in enumerate(sorted(picks.items())):
            m = {**meta[t], "accession": acc}
            c = _company(t, m, 100 + k if t.startswith("GC") else k, ambiguous=t == ambiguous)
            self.by_cik[m["cik"]] = (t, m, c)
            self.tmap[t] = m["cik"]

    def get_json(self, url):
        cik = url.split("CIK")[-1].removesuffix(".json") if "CIK" in url else None
        if "submissions" in url:
            _t, m, _c = self.by_cik[cik]
            return {
                "filings": {
                    "recent": {
                        "form": ["10-Q"],
                        "filingDate": ["2026-05-08"],
                        "accessionNumber": [m["accession"]],
                        "primaryDocument": ["q.htm"],
                        "items": [""],
                        "reportDate": [END],
                    }
                }
            }
        if "companyfacts" in url:
            return {"facts": self.by_cik[cik][2]["facts"]}
        raise AssertionError(f"unexpected SEC url {url}")

    def get(self, url):
        cik = str(int(url.split("/data/")[1].split("/")[0])).zfill(10)
        return self.by_cik[cik][2]["text"]


# ---------------------------------------------------------------- stubbed providers


class _Providers:
    """Anthropic batches and Gemini generateContent, answering from the gold (Flash-Lite with a scale
    slip on every large dollar figure). ``hold`` keeps a batch in progress, as an interrupted run sees."""

    def __init__(self, answers: dict[str, str]):
        self.answers, self.hold, self.posts, self.batches = answers, False, [], {}

    def _answer(self, user: str, model: str) -> str:
        ans = self.answers[user]
        if model.startswith("gemini"):
            a = json.loads(ans)
            for v in a["fields"].values():  # a scale slip: the figure in thousands, labelled millions
                if v.get("unit") == "USD" and abs(v.get("value") or 0) >= 1e6:
                    v["value"], v["unit"] = v["value"] / 1000, "USD_millions"
            ans = json.dumps(a)
        return ans

    def __call__(self, method, url, headers, body, *a, **k):
        if "generativelanguage" in url:
            model = url.split("/models/")[1].split(":")[0]
            text = self._answer(body["contents"][0]["parts"][0]["text"], model)
            return json.dumps(
                {
                    "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
                    "usageMetadata": {"promptTokenCount": 3000, "candidatesTokenCount": 400},
                    "modelVersion": model,
                }
            )
        if method == "POST":
            self.posts.append(body)
            bid = f"msgbatch_{len(self.posts)}"
            self.batches[bid] = body
            return json.dumps({"id": bid})
        bid = url.rstrip("/").split("/")[-1]
        if bid.startswith("res-"):
            reqs = self.batches[bid[4:]]["requests"]
            lines = []
            for r in reqs:
                p = r["params"]
                msg = {
                    "model": p["model"],
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 3000, "output_tokens": 400},
                    "content": [
                        {"type": "text", "text": self._answer(p["messages"][0]["content"], p["model"])}
                    ],
                }
                lines.append(
                    json.dumps({"custom_id": r["custom_id"], "result": {"type": "succeeded", "message": msg}})
                )
            return "\n".join(lines)
        status = "in_progress" if self.hold else "ended"
        return json.dumps(
            {"processing_status": status, "results_url": f"https://api.anthropic.com/res-{bid}"}
        )


def _answers(*folders: Path) -> dict[str, str]:
    sysmsg, tmpl = load_prompt("x1", "system.txt"), load_prompt("x1", "user.txt")
    out = {}
    for d in folders:
        items, _ = load_x1(d)
        for item, req in zip(items, x1_requests(items, system=sysmsg, template=tmpl), strict=True):
            out[req.user] = run._x1_answer(item[2], item[1], random.Random(0), False)
    return out


def _fill_labels(data: Path, gc_docs: set[str]) -> None:
    rows = list(csv.DictReader((data / "labels.csv").open()))
    for r in rows:
        if r["field_id"] == "going_concern_language":
            r.update(status="found", value="yes" if r["doc_id"] in gc_docs else "no")
        else:
            r.update(status="not_stated")
    with (data / "labels.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    audit = list(csv.DictReader((data / "xbrl_audit.csv").open()))
    for r in audit:
        r["matches(yes|no)"] = "yes"
    with (data / "xbrl_audit.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(audit[0]))
        w.writeheader()
        w.writerows(audit)


# ---------------------------------------------------------------- the dry run


def test_offline_pilot_dry_run_end_to_end(tmp_path, monkeypatch, capsys):
    data, hard, out = tmp_path / "x1_pilot", tmp_path / "x1_pilot_hard", tmp_path / "out_pilot"
    _pool, gc, meta = _fake_world()
    data.mkdir()
    (data / "meta.json").write_text(json.dumps(meta))
    (data / "gc_hits.json").write_text(json.dumps(gc))
    (data / "ticker_map.json").write_text(json.dumps({}))
    monkeypatch.setenv("PTS_AI_LEDGER", str(tmp_path / "spend_ledger.jsonl"))
    monkeypatch.setattr(api, "SLEEP", lambda s: None)
    no_net = patch("socket.socket", side_effect=AssertionError("offline only"))
    no_net.start()
    try:
        # step 2: select the sample (from the caches)
        chosen = sel.main(["--out", str(data)])
        gc_picks = [p for p in chosen["picks"] if p["case"] == "going_concern"]
        assert len({p["cik"] for p in chosen["picks"]}) == len(chosen["picks"])  # one pick per issuer
        assert "GC1W" not in {p["ticker"] for p in chosen["picks"]} or "GC1" not in {
            p["ticker"] for p in chosen["picks"]
        }

        # step 3: build the documents from (fake) EDGAR
        primary, reserve = bd.ticker_list(data / "pilot_tickers.txt")
        picks = {}
        for tok in primary + reserve:
            t, _, pin = tok.partition("=")
            picks[t] = pin or f"0001-26-{meta[t]['cik'][-6:]}"
        ambiguous_t = next(t for t in primary if "=" not in t)
        edgar = _Edgar(picks, meta, ambiguous=ambiguous_t)
        monkeypatch.setattr(bd, "get_json", edgar.get_json)
        monkeypatch.setattr(bd, "get", edgar.get)
        monkeypatch.setattr(bd, "ticker_map", lambda: edgar.tmap)
        bd.main(
            [
                "--tickers",
                str(data / "pilot_tickers.txt"),
                "--out",
                str(data),
                "--target",
                "14",
                "--seed",
                "20270115",
                "--audit-n",
                "10",
            ]
        )
        items = json.loads((data / "items.json").read_text())
        assert len(items) == 14 and len({i["cik"] for i in items}) == 14
        gx = json.loads((data / "gold_xbrl.json").read_text())
        left_out = json.loads((data / "xbrl_unresolved.json").read_text())
        ambiguous = {x["ticker"] for x in left_out for u in x["fields"] if u["field_id"] == "revenue"}
        assert ambiguous == {ambiguous_t} and all(
            "ambiguous" in u["reason"] for x in left_out for u in x["fields"]
        )
        for did, g in gx.items():
            if did.split("-")[0] in ambiguous:
                assert "revenue" not in g
                continue
            rev = g["revenue"]  # this quarter, never last year's comparative
            assert rev["end"] == END and rev["start"] == "2026-01-01" and rev["in_text"]
            assert g["fiscal_period"]["value"] in ("Q1FY2026", "Q3FY2026")
            assert g["operating_cash_flow"]["end"] == END
        june = [i for i in items if meta[i["ticker"]]["fiscal_year_end"] == "0630"]
        assert june and all(gx[i["doc_id"]]["fiscal_period"]["value"] == "Q3FY2026" for i in june)

        # step 4: label, then gold
        gc_docs = {i["doc_id"] for i in items if i["accession"] in {p["accession"] for p in gc_picks}}
        _fill_labels(data, gc_docs)
        gold_mod.main(["--data", str(data)])
        assert (data / "gold.json").exists()

        # step 4b: the built sample still meets the quotas after the build's exclusions
        res = sel.main(["--out", str(data), "--check-built"])
        assert res["going_concern"] == len(gc_picks) and res["companies"] == 14

        # step 5: tags and the flagship subset; step 6: seal both folders
        tags.main(["--data", str(data)])
        sub.main(["--data", str(data), "--out", str(hard), "--n", "8"])
        frz.main(["--exp", "x1", "--data", str(data)])
        frz.main(["--exp", "x1", "--data", str(hard)])

        # step 7: free dry runs
        for adapter in ("regex", "mock-noisy"):
            run.main(["--exp", "x1", "--data", str(data), "--adapter", adapter, "--out", str(out)])

        # step 9: the paid path, against stubs
        prov = _Providers(_answers(data, hard))
        monkeypatch.setattr(api, "TRANSPORT", prov)
        monkeypatch.setenv("PTS_AI_EVAL_ALLOW_PAID", "1")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "offline")
        monkeypatch.setenv("GEMINI_API_KEY", "offline")
        paid = ["--exp", "x1", "--live", "--month-cap-usd", "5", "--out", str(out)]
        haiku = [*paid, "--adapter", "anthropic", "--model", "claude-haiku-5-5", "--batch"]
        haiku += ["--repeat-share", "0.25", "--data", str(data)]

        prov.hold = True  # the batch is submitted but not finished when the run gives up
        with pytest.raises(SystemExit, match="not collected yet"):
            run.main(haiku)
        assert len(prov.posts) == 1
        ledger = [json.loads(x) for x in (tmp_path / "spend_ledger.jsonl").read_text().splitlines()]
        assert any(r.get("pending") for r in ledger)  # its worst case stays on the ledger, pending

        prov.hold = False  # the rerun collects the same batch and pays for nothing twice
        run.main(haiku)
        assert len(prov.posts) == 2  # the first batch collected, then one batch for the repeats
        run.main(
            [*paid, "--adapter", "anthropic", "--model", "claude-sonnet-5-6", "--batch", "--data", str(data)]
        )
        run.main(
            [*paid, "--adapter", "anthropic", "--model", "claude-opus-5-6", "--batch", "--data", str(hard)]
        )
        run.main(
            [
                *paid,
                "--adapter",
                "google",
                "--model",
                "gemini-3.5-flash-lite",
                "--repeat-share",
                "0.25",
                "--data",
                str(data),
            ]
        )
        n_posts = len(prov.posts)
        run.main(haiku)  # a third run of the same command sends nothing
        assert len(prov.posts) == n_posts

        # step 10: the comparison report
        rep = cmp_.main(["--data", str(data), "--hard-data", str(hard), "--runs", str(out)])
    finally:
        no_net.stop()
    assert set(rep["methods"]) >= {
        "claude-haiku-5-5",
        "claude-sonnet-5-6",
        "claude-opus-5-6",
        "gemini-3.5-flash-lite",
    }
    son = rep["methods"]["claude-sonnet-5-6"]["all"]
    assert son["correct"] == son["n"] > 0
    flash = rep["methods"]["gemini-3.5-flash-lite"]
    # The slip is found, and since revision 5.6 it is a scale error (wrong_unit), which also
    # reaches the screen's unit veto; before, base-dollar gold made it read as a wrong value.
    assert flash["outcomes"].get("wrong_unit", 0) > 0 and flash["systematic"]
    assert screen_unit_veto(rep, "gemini-3.5-flash-lite") > 0
    screen = rep["small_model_screen"]
    assert screen["claude-haiku-5-5"]["worth_confirming_for_routine_fields"] is True
    assert screen["gemini-3.5-flash-lite"]["worth_confirming_for_routine_fields"] is False
    assert rep["flagship_subset"]["claude-opus-5-6"]["n"] > 0
    md = (out / "pilot_report.md").read_text()
    assert md.startswith("# X1 pilot report (exploratory)")
    from pts.ai_eval.budget import Budget

    ledger = Budget(cap_usd=5, log_path=tmp_path / "spend_ledger.jsonl")
    assert not ledger._pending  # every reservation was settled or released
    assert 0 < ledger.spent_usd < 5


# ---------------------------------------------------------------- the checklist itself


class _Parsed(Exception):
    pass


SCRIPTS = {
    "experiments/ai/x1_pilot/select_sample.py": sel,
    "experiments/ai/x1/build_dataset.py": bd,
    "experiments/ai/x1/make_gold.py": gold_mod,
    "experiments/ai/x1_pilot/tag_cases.py": tags,
    "experiments/ai/x1_pilot/make_subset.py": sub,
    "experiments/ai/freeze.py": frz,
    "experiments/ai/run.py": run,
    "experiments/ai/x1_pilot/compare.py": cmp_,
}


def _checklist_commands() -> list[str]:
    text = (PILOT / "PILOT.md").read_text()
    section = text[text.index("## 9. Execution checklist") : text.index("## 10.")]
    blocks = section.split("```")[1::2]
    return [ln.strip() for b in blocks for ln in b.splitlines() if ln.strip()]


def test_every_checklist_command_is_complete_and_accepted(monkeypatch):
    """Each `uv run python` line in PILOT.md §9 names a script that exists and passes that script's
    own argument parser exactly as written (parsing only: nothing runs). The other lines are the
    git update and the SEC identity."""
    import argparse
    import shlex

    real = argparse.ArgumentParser.parse_args

    def parse_only(self, args=None, namespace=None):
        real(self, args, namespace)
        raise _Parsed

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parse_only)
    cmds = _checklist_commands()
    py = [c for c in cmds if c.startswith("uv run python ")]
    other = [c for c in cmds if not c.startswith("uv run python ")]
    assert other == [
        "git fetch origin && git switch research/phase6-7-selection-options && git pull",
        'export SEC_USER_AGENT="Your Name your-email@example.com"',
    ]
    seen = set()
    for c in py:
        argv = shlex.split(c)[3:]
        script, args = argv[0], argv[1:]
        assert script in SCRIPTS and (ROOT / script).exists(), c
        assert "..." not in c and "<" not in c, c  # nothing left for the reader to fill in
        with pytest.raises(_Parsed):
            SCRIPTS[script].main(args)
        seen.add(script)
    assert seen == set(SCRIPTS)  # every step's script appears
    live = [c for c in py if "--live" in c]
    assert live and all("--month-cap-usd 5" in c for c in live)  # no paid command without the cap


def screen_unit_veto(rep: dict, model: str) -> int:
    return rep["small_model_screen"][model]["unit_or_period_errors"]
