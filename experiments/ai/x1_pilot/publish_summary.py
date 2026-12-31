"""Export a fixed, public subset of a completed X1 run and push only that report."""

from __future__ import annotations

import math
import re
import subprocess
from datetime import datetime
from pathlib import Path

from costing import CHEAP, FLASH, MID, OPTIONAL, STRONG
from edgar_cache import load
from evidence import MANUAL, ROWS

BRANCH = "research/phase6-7-selection-options"
REF = "refs/heads/" + BRANCH
REPO = "brian-xue/practical-trading-system"
REPORT = Path("docs/phase6_7/results/x1_preflight_summary.md")
SUBJECT = "X1 pilot: publish provisional SEC coverage and cost summary"
TABLE_ISSUES = (
    "no_table_row unclear_table period_mismatch ambiguous_table possible_scale_error table_disagreement"
).split()
ISSUES = [
    "truncation",
    "table_lost_despite_number_hit",
    "rendering_search_miss",
    "hidden_markup_only",
    "no_recognized_rendering",
    "paired_disagreement",
    "multiple_current_values",
    "other_unit",
    "context_rejected",
    "invalid_fiscal_label",
    "no_tag_for_accession",
    *TABLE_ISSUES,
    *("full_text_" + k for k in TABLE_ISSUES),
]


def count(n):
    if type(n) is not int or n < 0:
        raise ValueError("Expected a nonnegative count")
    return n


def estimate(x):
    if type(x) not in (float, int) or not math.isfinite(x) or x < 0:
        raise ValueError("Invalid projection")
    return f"{x:.4f}"


def totals(group):
    hits = group["regex_status"]
    n = count(group["regex_provisional_n"])
    correct = count(group["regex_outcomes"].get("correct", 0))
    if correct > n:
        raise ValueError("Invalid provisional denominator")
    score = f"{correct}/{n}" if n else "n/a"
    return (
        f"{count(group['candidates'])}/{count(group['numeric_slots'])} | "
        f"{count(group['eligible'])} | {count(group['rendering'].get('cut_only', 0))} | "
        f"{count(hits.get('found', 0))}/{count(group['rows'])} | "
        f"{count(hits.get('not_stated', 0))} | {count(hits.get('extraction_failure', 0))} | {score} |"
    )


def report(analysis: Path) -> str:
    """No input prose or free-form keys. Never copy the local report, labels, notes or raw facts."""
    m = load(analysis / "manifest.json")
    c = load(analysis / "coverage.json")
    costs = load(analysis / "economics.json")
    docs, q, stats = m["documents"], m["quota_check"], c["documents"]
    periodic = [d for d in docs if d["kind"] == "periodic"]
    if (
        m["status"] != "provisional_no_owner_labels"
        or m["seed"] != 20270115
        or m["period"] != ["2025-07-01", "2026-06-30"]
        or q["companies"] != 14
        or q["familiarity"] != {"f": 4, "p": 4, "u": 4}
        or q["going_concern"] != 2
        or len(q["divisions"]) < 4
        or len(q["non_december"]) < 3
        or len(periodic) != 14
        or len({d["cik"] for d in periodic}) != 14
        or sum(d["pinned"] is True for d in periodic) != 2
        or len(docs) != stats["count"]
        or not 14 <= len(docs) <= 28
        or len({d["accession"] for d in docs}) != len(docs)
        or c["all"]["numeric_slots"] != len(docs) * len(ROWS)
        or costs["work"]["manual_rows"] != 2 * len(docs)
    ):
        raise ValueError("Incomplete or inconsistent X1 pilot results")
    retrieved = max(datetime.fromisoformat(d["retrieved_utc"]) for d in docs).date()
    lines = [
        "# X1 pilot | SEC preflight summary",
        "",
        "**Provisional.** No owner verification, XBRL self-score, paid inference or adoption decision.",
        f"Latest filing retrieval {retrieved}. Seed 20270115. Filing window July 2025 through June 2026.",
        f"14 issuers, 4/4/4 routine plus two pinned filings, {len(docs) - 14} releases. "
        f"{len(q['divisions'])} routine divisions and {len(q['non_december'])} non-December year ends.",
        f"{len(m['sample']['dropped'])} selection exclusions, {len(m['build_exclusions'])} build omissions "
        f"and {len(m['unparsed_search_hits'])} unparsed search hits.",
        "",
        "## Coverage",
        "",
        "Tagged and eligible counts use seven numeric fields per document. Release references come "
        "from the associated periodic filing and may be unavailable at release time. "
        "Regex attempts include manual fields. The last column scores only provisionally supported "
        "amounts. A missing number spelling cannot establish absence.",
        "",
        "| Group | Tagged/slots | Eligible | Only in full text | Regex found/all | "
        "Abstain | Parse error | Correct/scored |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        "| All | " + totals(c["all"]),
    ]
    for dim, keys in (
        ("form", ("10-K", "10-Q", "8-K")),
        ("non_december", ("True", "False")),
        ("field_id", (*ROWS, *MANUAL, "fiscal_period")),
    ):
        for key in keys:
            if key in c[dim]:
                lines.append(f"| {dim} · {key} | " + totals(c[dim][key]))
    for kind in ("periodic", "release"):
        for field in ROWS:
            if kind in c["kind_by_field"]:
                lines.append(f"| {kind} · {field} | " + totals(c["kind_by_field"][kind][field]))
    lines.extend(
        [
            "",
            "## Filing references and input lengths",
            "",
            "| SEC filing | CIK | SIC | Full chars | Input chars | Tokens¹ | Tagged | Eligible | Issues |",
            "|---|---|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for d in docs:
        acc, cik, form, sic = d["accession"], d["cik"], d["form"], str(d["sic"])
        if (
            not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", acc)
            or not re.fullmatch(r"[0-9]{10}", cik)
            or form not in ("10-Q", "10-K", "8-K")
            or not re.fullmatch(r"[0-9]{1,4}|unknown", sic)
        ):
            raise ValueError("Invalid SEC filing metadata")
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{acc}-index.html"
        group = c["doc_id"][d["doc_id"]]
        issues = ", ".join(f"{key} {n}" for key in ISSUES if (n := count(group["issues"].get(key, 0))))
        lines.append(
            f"| [{form} {acc}]({url}) | {cik} | {sic} | {count(d['chars_full'])} | "
            f"{count(d['chars_sent'])} | "
            f"{count(d['est_input_tokens'])} | {count(group['candidates'])} | {count(group['eligible'])} | "
            f"{issues or '—'} |"
        )
    lines.extend(
        [
            "",
            "¹ Estimated input tokens including the prompt.",
            "",
            "## Diagnostics",
            "",
            "Counts can overlap. Disagreements require adjudication.",
            "",
        ]
    )
    groups = [
        (
            "Documents",
            stats,
            "count cut chars_full chars_sent chars_lost est_input_tokens dense_input_tokens "
            "adjusted_language multiple_scales cash_flow_ytd",
        ),
        (
            "Structured",
            c["all"]["structured"],
            "selected invalid_fiscal_label no_tag_for_accession other_unit "
            "multiple_current_values context_rejected",
        ),
        ("Number spellings", c["all"]["rendering"], "in_input cut_only not_detected"),
        (
            "Context flags",
            c["all"]["context_flags"],
            "other_end_dates other_units multiple_starts_at_report_end nonmatching_form post_period_shares",
        ),
        ("Review", c["all"]["review"], "auto_candidate verify judgement unresolved"),
        (
            "Issues",
            c["all"]["issues"],
            " ".join([*ISSUES, "provisional_match"]),
        ),
        (
            "Paired documents",
            c["paired_comparisons"],
            "agree different_period potential_conflict insufficient_evidence",
        ),
        (
            "Provisional regex",
            c["all"]["regex_outcomes"],
            "correct false_abstention wrong_value wrong_period "
            "wrong_unit unsupported extraction_failure schema_failure gold_invalid",
        ),
    ]
    for title, values, keys in groups:
        lines.append(f"- **{title}** — " + ", ".join(f"{k} {count(values.get(k, 0))}" for k in keys.split()))
    work = costs["work"]
    lines.extend(
        [
            "",
            "## Projected workload and costs",
            "",
            f"{count(work['manual_rows'])} labels, {count(work['relabel_rows'])} repeats, "
            f"{count(work['audit_rows'])} audits and {count(work['extra_checks'])} additional checks. "
            f"Estimated minutes {estimate(work['projected_minutes'])}.",
            f"Four comparison arms USD {estimate(costs['base_typical_usd'])} typical and "
            f"USD {estimate(costs['base_capped_usd'])} capped with retries. Holds are separate. "
            "The last arm is optional. Figures use repository prices and assumed token densities.",
            "",
            "| Arm | Docs | Repeats | Typical USD | Capped USD | Retry USD | "
            "Batch holds USD | Max single hold USD |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for model, a in zip(
        (CHEAP, FLASH, MID, STRONG, OPTIONAL), costs["pilot_arms_last_optional"], strict=True
    ):
        if a["model"] != model:
            raise ValueError("Unexpected cost arm")
        lines.append(
            f"| {model} | {count(a['docs'])} | {count(a['repeats'])} | "
            + " | ".join(
                estimate(a[k])
                for k in (
                    "typical_usd",
                    "capped_with_retries_usd",
                    "retry_part_usd",
                    "batch_holds_sum_usd",
                    "peak_single_hold_usd",
                )
            )
            + " |"
        )
    lines.extend(
        ["", "| Policy | Calls | Typical USD | Capped USD | Dense capped USD |", "|---|---:|---:|---:|---:|"]
    )
    for name in (
        "A rules only",
        "B cheap on all",
        "B cheap on releases only",
        "C cheap then mid on hard",
        "C cheap then flagship on hard",
        "D flagship on all",
    ):
        s = costs["scenarios"][name]
        lines.append(
            f"| {name} | {count(s['calls'])} | {estimate(s['typical_usd'])} | "
            f"{estimate(s['capped_with_retries_usd'])} | {estimate(s['dense_capped_usd'])} |"
        )
    return "\n".join(lines) + "\n"


ORIGINS = {
    prefix + REPO + suffix
    for prefix in ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
    for suffix in ("", ".git")
}


def git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=root, check=True, stdout=subprocess.PIPE, text=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(
            "Git operation failed. Check Git access and retry --publish. Local results are preserved."
        ) from exc


def check_checkout(root: Path):
    if (
        git(root, "branch", "--show-current").strip() != BRANCH
        or git(root, "rev-parse", "--show-prefix").strip()
    ):
        raise SystemExit(f"Publish only from the repository root on {BRANCH}.")
    for direction in ((), ("--push",)):
        urls = git(root, "remote", "get-url", *direction, "--all", "origin").splitlines()
        if len(urls) != 1 or urls[0].rstrip("/") not in ORIGINS:
            raise SystemExit(f"Publish requires a single origin at github.com/{REPO}.")


def remote_head(root: Path):
    return git(root, "ls-remote", "--exit-code", "origin", REF).split()[0]


def publish(root: Path, analysis: Path):
    try:
        body = report(analysis)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise SystemExit("Incomplete or invalid X1 results. No report published.") from exc
    push_report(root, REPORT, SUBJECT, body)


def push_report(root: Path, report_path: Path, subject: str, body: str):
    """Push one generated report, without including unrelated history or staged files."""
    check_checkout(root)
    remote = remote_head(root)
    head = git(root, "rev-parse", "HEAD").strip()
    path = str(report_path)
    dest = root / report_path
    if report_path.is_absolute() or dest.resolve() != root.resolve() / report_path or dest.is_symlink():
        raise SystemExit("Refusing a redirected report path.")
    if git(root, "status", "--porcelain", "--untracked-files=all", "--ignored", "--", path):
        if (
            not dest.is_file()
            or dest.read_text() != body
            or (
                git(root, "diff", "--cached", "--name-only", "--", path)
                and git(root, "show", ":" + path) != body
            )
        ):
            raise SystemExit(f"Preserving local edits to {path}.")
    if head == remote:
        if not dest.exists() or dest.read_text() != body:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body)
        if git(root, "status", "--porcelain", "--untracked-files=all", "--", path):
            git(root, "add", "--", path)
            git(root, "commit", "--only", "-m", subject, "--", path)
            head = git(root, "rev-parse", "HEAD").strip()
    if head != remote:
        # A failed push may leave exactly one report commit. Never send other local history.
        if (
            git(root, "rev-list", "--parents", "-n", "1", head).split() != [head, remote]
            or git(root, "diff", "--name-only", remote, head).splitlines() != [path]
            or git(root, "log", "-1", "--format=%B", head).strip() != subject
            or git(root, "show", head + ":" + path) != body
        ):
            raise SystemExit(
                "Local history differs from GitHub. Sync the research branch before retrying --publish."
            )
        git(root, "push", "--no-follow-tags", "--recurse-submodules=no", "origin", head + ":" + REF)
        if remote_head(root) != head:
            raise SystemExit("Remote changed during publication. Check the research branch before retrying.")
    elif git(root, "show", head + ":" + path) != body:
        raise SystemExit("Report does not match GitHub. Check the research branch.")
    print(f"X1 summary on GitHub: https://github.com/{REPO}/blob/{head}/{path}")
