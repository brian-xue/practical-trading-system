"""Offline integration tests. Fixtures are never copied into research deliverables."""

# ruff: noqa: E402
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import pytest
from test_x1_pilot_dryrun import _company, _fake_world

PILOT = Path(__file__).resolve().parents[1] / "experiments/ai/x1_pilot"
sys.path.insert(0, str(PILOT))

import analyze_summary
import edgar_cache
import evidence
import preflight as pf
import publish_summary as pub
from edgar_cache import Archive, load


def transport(drop=False):
    _, gc, meta = _fake_world()
    ciks = {d["cik"]: t for t, d in meta.items() if not t.endswith("W")}

    def download(self, url):
        def obj(x):
            return 200, json.dumps(x).encode()

        if "efts.sec" in url:
            hits = (
                [
                    {
                        "_source": {
                            "display_names": [f"Example ({r['ticker']}) (CIK {r['cik']})"],
                            "form": r["form"],
                            "file_date": r["filed"],
                            "adsh": r["accession"],
                        }
                    }
                    for r in gc
                ]
                if url.endswith("from=0")
                else []
            )
            return obj({"hits": {"hits": hits}})
        if "company_tickers" in url:
            return obj({k: {"ticker": k, "cik_str": v["cik"]} for k, v in meta.items()})
        cik = re.search(r"(?:CIK|data/)(\d+)", url)[1].zfill(10)
        t = ciks[cik]
        acc = next((r["accession"] for r in gc if r["ticker"] == t), f"0000000001-26-{cik[-6:]}")
        release = "0000000002-26-" + cik[-6:]
        m = {**meta[t], "accession": acc}
        co = _company(t, m, int(cik[-3:]))
        if "submissions" in url:
            return obj(
                {
                    "name": t,
                    "sic": m["sic"],
                    "fiscalYearEnd": m["fiscal_year_end"],
                    "filings": {
                        "recent": {
                            "form": ["10-Q", "8-K"],
                            "filingDate": ["2026-05-15", "2026-05-10"],
                            "reportDate": ["2026-03-31", "2026-03-31"],
                            "primaryDocument": ["filing.htm", "k.htm"],
                            "accessionNumber": [acc, release],
                            "items": ["", "2.02"],
                        }
                    },
                }
            )
        if "companyfacts" in url:
            return obj({"facts": co["facts"]})
        if "-index.html" in url:
            return 200, (
                b'<tr><td><a href="ex992.htm">99</a></td><td>EX-99.2</td></tr>'
                b'<tr><td><a href="news.htm">earnings</a></td><td>EX-99.1</td></tr>'
            )
        if "news.htm" in url:
            return 200, b"Adjusted EPS. Outlook and guidance. We expect improved demand."
        assert url.endswith("filing.htm")
        raw = (
            co["text"]
            .replace("Total revenues", "Total revenue")
            .replace("Total revenue", "Three months ended March 31, 2026\nTotal revenue")
        )
        return 200, ("Microsoft" if drop and t.startswith("GC") else raw).encode()

    return download


def test_full_preflight_and_read_only_replay(tmp_path, monkeypatch):
    monkeypatch.setattr(Archive, "download", transport())
    result = pf.run(tmp_path)
    folder = tmp_path / "results"
    report = folder / "analysis"
    manifest = load(report / "manifest.json")
    assert manifest["quota_check"]["companies"] == 14
    assert manifest["quota_check"]["familiarity"] == {"f": 4, "p": 4, "u": 4}
    assert len(manifest["documents"]) == 28
    assert all(d["retrieved_utc"] and d["raw_sha256"] and d["input_sha256"] for d in manifest["documents"])
    assert all(d["source_url"].endswith("news.htm") for d in manifest["documents"] if d["form"] == "8-K")
    assert result["all"]["numeric_slots"] == 196
    assert result["all"]["regex_provisional_n"] > 0
    assert result["kind"]["release"]["regex_provisional_accuracy"] is None
    assert len(load(report / "pairs.json")) == 98
    assert (report / "REPORT.md").exists() and (report / "DECISION.md").exists()
    assert all(not r["verified"] for r in load(report / "provisional.json"))
    assert not list(folder.rglob("gold.json")) and not list(folder.rglob("protocol.lock"))
    assert "prediction" not in (folder / "blind_locations.json").read_text()
    for name, n, key in (
        ("labels", 56, "status"),
        ("relabel", 20, "status"),
        ("xbrl_audit", 10, "matches(yes|no)"),
    ):
        with (folder / "pilot" / (name + ".csv")).open() as f:
            rr = list(csv.DictReader(f))
        assert len(rr) == n and all(not r[key] for r in rr)
    (folder / "pilot/labels.csv").write_text("private hand edits")
    with pytest.raises(SystemExit, match="Preserving"):
        pf.run(tmp_path)
    monkeypatch.undo()
    assert pf.run(tmp_path, offline=True) == result
    assert (folder / "pilot/labels.csv").read_text() == "private hand edits"
    assert (tmp_path / "replay/analysis/manifest.json").read_bytes() == (
        report / "manifest.json"
    ).read_bytes()


def test_exclusion_does_not_silently_reduce_quota(tmp_path, monkeypatch):
    monkeypatch.setattr(Archive, "download", transport(drop=True))
    with pytest.raises(SystemExit, match="going-concern"):
        pf.run(tmp_path)
    assert not (tmp_path / "results").exists()
    assert any(s["reason"] == "names_track_a" for s in load(tmp_path / "last_failure.json")["skipped"])


def test_cache_fail_closed(tmp_path, monkeypatch):
    url = "https://www.sec.gov/files/company_tickers.json"
    cache = Archive(tmp_path, True)
    with pytest.raises(SystemExit, match="Offline"):
        cache.read(url)
    with pytest.raises(ValueError, match="SEC HTTPS"):
        cache.read("https://not-sec.invalid")
    cache = Archive(tmp_path)
    monkeypatch.setattr(Archive, "download", transport())
    cache.read(url)
    (tmp_path / cache.entries[url]["file"]).write_bytes(b"edit")
    with pytest.raises(ValueError, match="integrity"):
        cache.read(url)


def test_table_control_is_independent_of_gold():
    src = (
        "Statements of Income (in millions)\nThree months ended March 31, 2026\n"
        "Total revenue $ 120 137\nNet income (5) 2\n"
    )
    pred, rows = evidence.extract(src, ["largest_customer_share", "going_concern_language"])
    assert pred["revenue"]["status"] == "not_stated"  # existing regex does not handle the dollar sign
    assert rows["net_income"][0]["value"] == -5000000
    ref = {"value": 120000000, "start": "2026-01-01", "end": "2026-03-31"}
    assert evidence.compare(rows["revenue"], ref) == "exact_table_match"
    assert evidence.compare(rows["revenue"], dict(ref, value=120000)) == "possible_scale_error"
    assert evidence.compare(rows["revenue"], dict(ref, end="2026-06-30")) == "period_mismatch"
    adjusted = evidence.read_tables(src.replace("(in", "Non-GAAP (in"))
    assert evidence.compare(adjusted["revenue"], ref) == "unclear_table"


def test_quota_metadata_and_99_2(monkeypatch):
    for fye in ("", "1230", "1231", "0000", None):
        assert not pf.select.non_december({"fiscal_year_end": fye})
    assert pf.select.non_december({"fiscal_year_end": "0630"})
    assert not pf.select._better("X", {"X": {"sic": None}}, [])
    build = pf.diag.build
    monkeypatch.setattr(
        build,
        "get_json",
        lambda _: {
            "directory": {"item": [{"name": "ex992.htm"}, {"name": "ex9910.htm"}, {"name": "ex99-1.htm"}]}
        },
    )
    assert build.exhibit_991("1", "abc").endswith("/ex99-1.htm")


def test_design_has_no_observed_rates_or_model_results():
    plan = pf.plan()
    assert plan["baseline_accuracy"] is None and plan["empirical_coverage"] is None
    assert plan["pool_counts"] == {"f": 12, "p": 12, "u": 16}
    model = next(v for k, v in plan.items() if k.startswith("assumed_"))
    cheap = model["pilot_arms_last_optional"][0]
    assert cheap["repeats"] == 6 and cheap["retry_part_usd"] > 0
    assert model["work"]["relabel_rows"] == 20


def test_truncation_and_unavailable_tag_are_separate():
    f = {
        "value": 129234000,
        "start": "2025-01-01",
        "end": "2025-12-31",
        "fy": 2025,
        "fp": "FY",
        "ask": "year",
        "in_text": False,
    }
    full = "Statements of income (in thousands)\nYear ended December 31, 2025\nRevenue 129,234"
    tables = evidence.read_tables(full)["revenue"]
    assert evidence.compare(tables, f) == "exact_table_match"
    row = pf.diag.assess("revenue", f, [], "", "cover", full, full, [], tables)
    assert row["issue"] == "truncation" and not row["eligible"]
    assert row["full_table_check"] == "exact_table_match"
    missing = pf.diag.assess("revenue", None, [], "", full, full, full, tables, tables)
    assert missing["issue"] == "no_tag_for_accession" and missing["review"] == "verify"
    assert (
        pf.diag.structured_state(None, [{"unit": "USD"}], "ambiguous: two", "USD")
        == "multiple_current_values"
    )


def test_conflict_with_release_withholds_provisional_score():
    def row(kind, val):
        return dict(
            ticker="T",
            doc_id=kind,
            kind=kind,
            xbrl="selected",
            field_id="revenue",
            review="auto_candidate",
            rendering="in_input",
            sent_table_rows=[dict(end="2026-03-31", months=3, value=val, issues=[])],
        )

    rows = [row("periodic", 20), row("release", 23)]
    assert pf.diag.cross_documents(rows)[0]["comparison"] == "potential_conflict"
    assert all(r["regex_score"]["outcome"] == "unscored" for r in rows)


@pytest.mark.parametrize(
    "agent",
    [
        "analyst@example.invalid",
        "Test Analyst analyst@example.invalid",
        "Project/1.0 (contact: analyst+data@example.invalid) research",
    ],
)
def test_contact_from_repo_dotenv_reaches_request(tmp_path, monkeypatch, agent, capsys):
    from unittest.mock import MagicMock

    path = tmp_path / ".env"
    path.write_text(f'\ufeffexport SEC_USER_AGENT="{agent}" # local only\nX1_UNRELATED=test-secret\n')
    monkeypatch.setattr(edgar_cache, "ENV_FILE", path)
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    monkeypatch.delenv("X1_UNRELATED", raising=False)
    monkeypatch.setattr(edgar_cache.getpass, "getpass", lambda *_: pytest.fail("unexpected prompt"))
    monkeypatch.setattr(sys, "argv", ["preflight.py", "--check-config"])
    pf.main()
    out, err = capsys.readouterr()
    assert "repository .env" in out and agent not in out + err and "test-secret" not in out + err
    assert "X1_UNRELATED" not in edgar_cache.os.environ
    assert "SEC_USER_AGENT" not in edgar_cache.os.environ
    cache = Archive(tmp_path / "cache")
    opener = MagicMock()
    resp = opener.return_value.__enter__.return_value
    resp.status, resp.read.return_value = 200, b"{}"
    monkeypatch.setattr(cache.opener, "open", opener)
    cache.read("https://www.sec.gov/files/company_tickers.json")
    assert opener.call_args.args[0].get_header("User-agent") == agent
    assert all(agent.encode() not in p.read_bytes() for p in cache.folder.iterdir())


def test_contact_precedence_and_empty_fallback(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    monkeypatch.setattr(edgar_cache, "ENV_FILE", path)
    path.write_text("SEC_USER_AGENT=Test User file@example.invalid\n")
    monkeypatch.setenv("SEC_USER_AGENT", "shell@example.invalid")
    assert pf.sec_user_agent() == ("shell@example.invalid", "environment")
    monkeypatch.setenv("SEC_USER_AGENT", "  ")
    assert pf.sec_user_agent() == ("Test User file@example.invalid", "repository .env")
    path.write_text("SEC_USER_AGENT=\n")
    with pytest.raises(SystemExit, match="missing or empty"):
        pf.sec_user_agent()


@pytest.mark.parametrize(
    "invalid", ["private-no-email", "私有 test@example.invalid", "test@example.invalid\r\nX-Other: secret"]
)
def test_contact_invalid_before_network_and_redacted(tmp_path, monkeypatch, invalid):
    monkeypatch.setenv("SEC_USER_AGENT", invalid)
    cache = Archive(tmp_path)
    monkeypatch.setattr(cache.opener, "open", lambda *a, **kw: pytest.fail("network"))
    with pytest.raises(SystemExit, match="SEC_USER_AGENT from environment") as exc:
        cache.download("https://www.sec.gov/files/company_tickers.json")
    assert invalid not in str(exc.value)


def test_contact_never_written_and_rate_limit_stops(tmp_path, monkeypatch):
    import urllib.error
    from unittest.mock import Mock

    ua = "Local Test analyst@example.invalid"
    monkeypatch.setenv("SEC_USER_AGENT", ua)
    cache = Archive(tmp_path)
    url = "https://www.sec.gov/files/company_tickers.json"
    fail = urllib.error.HTTPError(url, 429, "limit", {"Retry-After": "60"}, None)
    opener = Mock(side_effect=fail)
    monkeypatch.setattr(cache.opener, "open", opener)
    with pytest.raises(SystemExit, match="Retry-After 60"):
        cache.read(url)
    assert opener.call_count == 1 and not list(tmp_path.iterdir())
    monkeypatch.setattr(Archive, "download", transport())
    cache.read(url)
    assert all(ua.encode() not in f.read_bytes() for f in tmp_path.iterdir())


def test_number_retained_but_statement_cut():
    f = {
        "value": 129234000,
        "start": "2025-01-01",
        "end": "2025-12-31",
        "fy": 2025,
        "fp": "FY",
        "ask": "year",
        "in_text": True,
    }
    full = "Statements of income (in thousands)\nYear ended December 31, 2025\nRevenue 129,234"
    rows = evidence.read_tables(full)["revenue"]
    text = "Expense 129,234"
    row = pf.diag.assess("revenue", f, [], "", text, full, full, [], rows)
    assert row["issue"] == "table_lost_despite_number_hit" and row["review"] == "verify"
    assert row["rendering"] == "in_input"


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    """Use a real local bare remote. Never change the project checkout or access GitHub."""
    root, remote = tmp_path / "mac", tmp_path / "origin.git"
    root.mkdir()
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    pub.git(root, "init", "--bare", "-q", str(remote))
    pub.git(root, "init", "-q", "-b", pub.BRANCH)
    pub.git(root, "config", "user.name", "Test")
    pub.git(root, "config", "user.email", "test@example.invalid")
    pub.git(root, "remote", "add", "origin", str(remote))
    pub.git(root, "commit", "--allow-empty", "-m", "initial")
    pub.git(root, "push", "-q", "origin", "HEAD:" + pub.REF)
    monkeypatch.setattr(pub, "ORIGINS", {str(remote)})
    monkeypatch.setattr(pf, "ROOT", root)
    monkeypatch.setattr(pf, "WORK", root / "runs/ai/x1_preflight")
    monkeypatch.setattr(pf, "inputs", lambda: {})
    monkeypatch.setattr(Archive, "download", transport())
    monkeypatch.setattr(sys, "argv", ["preflight.py", "--publish"])
    return root, remote


def test_public_summary_only_and_reuse(checkout, monkeypatch, capsys):
    root, remote = checkout
    marker = "private-owner@example.invalid"
    (root / ".env").write_text("SEC_USER_AGENT=" + marker)
    (root / "unrelated.txt").write_text(marker)
    pub.git(root, "add", "unrelated.txt")
    pf.main()
    first = pub.remote_head(root)
    path = str(pub.REPORT)
    assert pub.git(remote, "ls-tree", "-r", "--name-only", first).splitlines() == [path]
    body = pub.git(remote, "show", first + ":" + path)
    assert "196/196" in body and "www.sec.gov/Archives/" in body and "C cheap then mid" in body
    assert "not_detected" in body and "provisional_match" in body
    derived = analyze_summary.breakdown(body)
    assert "| All | 14 | 98/98 | 98 | 0/98 | 42 / 0 |" in derived
    assert "| Only periodic | 98 | 98 |" in derived
    assert marker not in derived
    assert not any(
        k in body for k in (marker, "We expect improved demand", "prediction", "GC1", "sample_manifest")
    )
    assert pub.git(root, "diff", "--cached", "--name-only").splitlines() == ["unrelated.txt"]
    assert "X1 summary on GitHub" in capsys.readouterr().out
    monkeypatch.setattr(pf, "run", lambda *_: pytest.fail("Completed results must be reused"))
    results = pf.WORK / "results"
    for file in (
        "pilot/labels.csv",
        "analysis/REPORT.md",
        "analysis/provisional.json",
        "analysis/triage.csv",
    ):
        (results / file).write_text(marker)
    for file in ("manifest", "coverage", "economics"):
        src = results / f"analysis/{file}.json"
        data = load(src)
        data["notes"] = marker
        if file == "manifest":
            data["documents"][0].update(issuer=marker, source_url=marker)
        if file == "coverage":
            data["all"]["issues"][marker] = 123
        src.write_text(json.dumps(data))
    pf.main()
    assert pub.remote_head(root) == first
    assert (root / pub.REPORT).read_text() == body
    assert (results / "pilot/labels.csv").read_text() == marker
    assert marker not in capsys.readouterr().out
    (root / pub.REPORT).write_text(marker)
    with pytest.raises(SystemExit, match="Preserving local edits"):
        pf.main()
    assert (root / pub.REPORT).read_text() == marker
    assert pub.remote_head(root) == first


def test_publish_retry_after_push_failure(checkout):
    root, remote = checkout
    before = pub.remote_head(root)
    pub.git(remote, "config", "receive.denyNonFastForwards", "true")
    hook = remote / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    with pytest.raises(SystemExit, match="retry --publish"):
        pf.main()
    pending = pub.git(root, "rev-parse", "HEAD").strip()
    assert pending != before == pub.remote_head(root)
    hook.write_text("#!/bin/sh\nexit 0\n")
    pf.main()
    assert pub.remote_head(root) == pending
    pub.git(root, "commit", "--allow-empty", "-m", "unrelated local commit")
    with pytest.raises(SystemExit, match="Local history"):
        pf.main()
    assert pub.remote_head(root) == pending


def test_publish_refuses_wrong_checkout_before_fetching(checkout):
    root, _ = checkout
    pub.git(root, "switch", "-qc", "another-branch")
    with pytest.raises(SystemExit, match="repository root"):
        pf.main()
    pub.git(root, "switch", "-q", pub.BRANCH)
    pub.git(root, "remote", "set-url", "--push", "origin", "/unexpected/remote.git")
    with pytest.raises(SystemExit, match="single origin"):
        pf.main()
    assert not pf.WORK.exists()


def test_publish_requires_complete_results_and_strict_public_identifiers(checkout):
    root, _ = checkout
    before = pub.remote_head(root)
    folder = pf.WORK / "results/analysis"
    folder.mkdir(parents=True)
    with pytest.raises(SystemExit, match="Incomplete"):
        pf.main()
    example = root / "example"
    pf.run(example)
    src = example / "results/analysis/manifest.json"
    for key, value in (("accession", "private@example.invalid"), ("sic", "1000|owner"), ("pinned", False)):
        data = json.loads(src.read_text())
        next(d for d in data["documents"] if d["pinned"])[key] = value
        (folder / "manifest.json").write_text(json.dumps(data))
        for filename in ("coverage.json", "economics.json"):
            (folder / filename).write_bytes((src.parent / filename).read_bytes())
        with pytest.raises(SystemExit, match="invalid X1 results"):
            pf.main()
    assert not (root / pub.REPORT).exists()
    assert pub.remote_head(root) == before


def test_paired_hit_bounds():
    assert analyze_summary.overlap(6, 1, 5) == (0, 1)
    assert analyze_summary.overlap(7, 7, 5) == (5, 5)
    assert analyze_summary.overlap(5, 4, 4) == (3, 4)
    with pytest.raises(ValueError, match="exceed"):
        analyze_summary.overlap(6, 7, 5)


def test_public_analysis_refuses_inconsistent_tables(tmp_path, monkeypatch):
    monkeypatch.setattr(Archive, "download", transport())
    pf.run(tmp_path)
    text = pub.report(tmp_path / "results/analysis")
    with pytest.raises(ValueError, match="Issue counts"):
        analyze_summary.breakdown(text.replace("provisional_match 42", "provisional_match 41"))
    with pytest.raises(ValueError, match="Document lengths"):
        analyze_summary.breakdown(text.replace("count 28, cut", "count 27, cut"))
    with pytest.raises(ValueError, match="Field counts"):
        analyze_summary.breakdown(text.replace("periodic · revenue | 14/14", "periodic · revenue | 13/14"))
