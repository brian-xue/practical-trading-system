"""Reconcile the published X1 coverage tables using only the public Markdown on stdin."""

from __future__ import annotations

import hashlib
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass

from select_sample import sic_division


@dataclass
class Filing:
    form: str
    cik: str
    sic: str
    full: int
    sent: int
    tokens: int
    tagged: int
    hits: int
    issues: Counter

    @property
    def matches(self):
        # This residual is safe only after reconciling all published issue counts.
        return 7 - self.issues.total()


def counts(s):
    return Counter({key: int(n) for key, n in re.findall(r"([a-z_]+) (\d+)", s)})


def overlap(tagged, periodic, release):
    """Bounds on the intersection of two subsets of one issuer's tagged fields."""
    if not (0 <= periodic <= tagged and 0 <= release <= tagged):
        raise ValueError("Input hits exceed the shared reference set")
    return max(0, periodic + release - tagged), min(periodic, release)


def parse(text):
    filings = {}
    groups, diagnostics = {}, {}
    for line in text.splitlines():
        if line.startswith("- **"):
            diagnostics[line.split("**")[1]] = counts(line)
        if not line.startswith("| "):
            continue
        label, *cells = [x.strip() for x in line.strip("|").split("|")]
        if label.startswith("["):
            form, acc = label[1:].split("]")[0].split()
            cik, sic, *numbers, issues = cells
            if acc in filings or form not in {"10-K", "10-Q", "8-K"} or not re.fullmatch(r"\d{10}", cik):
                raise ValueError("Invalid or repeated filing")
            d = Filing(form, cik, sic, *map(int, numbers), counts(issues))
            if not (
                0 <= d.matches <= d.hits <= d.tagged <= 7
                and 0 < d.sent <= d.full
                and d.issues["truncation"] <= d.tagged - d.hits
            ):
                raise ValueError("Invalid per-document counts")
            filings[acc] = d
        elif label == "All" or " · " in label:
            tagged, slots = map(int, cells[0].split("/"))
            scored = 0 if cells[-1] == "n/a" else int(cells[-1].split("/")[1])
            groups[label] = (tagged, slots, int(cells[1]), int(cells[2]), scored)
    return list(filings.values()), groups, diagnostics


def coverage(docs):
    return (
        sum(d.tagged for d in docs),
        7 * len(docs),
        sum(d.hits for d in docs),
        sum(d.issues["truncation"] for d in docs),
        sum(d.matches for d in docs),
    )


def reconcile(docs, groups, diagnostics):
    """Fail closed if another run has unreported issue classes or incompatible denominators."""
    periodic = {d.cik: d for d in docs if d.form != "8-K"}
    releases = {d.cik: d for d in docs if d.form == "8-K"}
    if (
        len(periodic) != 14
        or len(periodic) + len(releases) != len(docs)
        or not releases.keys() <= periodic.keys()
    ):
        raise ValueError("Expected one periodic and up to one release per pilot issuer")
    for cik, r in releases.items():
        if (r.sic, r.tagged) != (periodic[cik].sic, periodic[cik].tagged):
            raise ValueError("Incompatible paired references")
    for form in {d.form for d in docs}:
        if coverage([d for d in docs if d.form == form]) != groups["form · " + form]:
            raise ValueError("Form counts do not reconcile")
    for kind, by_cik in (("periodic", periodic), ("release", releases)):
        rows = [v for k, v in groups.items() if k.startswith(kind + " · ")]
        if by_cik and (
            len(rows) != 7 or tuple(map(sum, zip(*rows, strict=True))) != coverage(by_cik.values())
        ):
            raise ValueError("Field counts do not reconcile")
    issues = Counter()
    for d in docs:
        issues.update(d.issues)
        issues["provisional_match"] += d.matches
    if issues != diagnostics["Issues"] or coverage(docs) != groups["All"]:
        raise ValueError("Issue counts do not reconcile")
    totals = diagnostics["Documents"]
    if (len(docs), sum(d.full for d in docs), sum(d.sent for d in docs), sum(d.tokens for d in docs)) != (
        totals["count"],
        totals["chars_full"],
        totals["chars_sent"],
        totals["est_input_tokens"],
    ):
        raise ValueError("Document lengths do not reconcile")
    return periodic, releases


def breakdown(text):
    docs, groups, diagnostics = parse(text)
    p, r = reconcile(docs, groups, diagnostics)
    lines = [
        "# X1 | Reconciliation by issuer and industry",
        "",
        f"Source SHA-256 `{hashlib.sha256(text.encode()).hexdigest()}`.",
        "",
        "Seven numeric fields per document. Each periodic filing supplies one reference set. "
        "Its paired release reuses that set retrospectively. Hits require an eligible spelling. "
        "Matches additionally require provisional table support. No owner labels enter these counts.",
        "",
        "## Issuer coverage",
        "",
        "| CIK | SIC | Form | Tagged / 7 | Periodic hits | Release hits | Matches P / R | Cut only |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    by_division = defaultdict(list)
    bounds = []
    for cik, d in sorted(p.items()):
        rel = r.get(cik)
        by_division[sic_division(d.sic)].append(cik)
        if rel:
            bounds.append(overlap(d.tagged, d.hits, rel.hits))
        lines.append(
            f"| {cik} | {d.sic} | {d.form} | {d.tagged} | {d.hits} | {rel.hits if rel else '—'} | "
            f"{d.matches} / {rel.matches if rel else '—'} | {d.issues['truncation']} |"
        )
    lines.extend(
        [
            "",
            "P and R denote periodic filings and releases. A dash means no paired release. "
            "Cut only counts periodic spellings found exclusively in the longer filing.",
            "",
            "## SIC division",
            "",
            "| Division | Issuers | Periodic tagged / slots | Periodic hits | Release hits / tags | "
            "Matches P / R |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, ids in [*sorted(by_division.items()), ("All", list(p))]:
        tagged, slots, hits, _, matched = coverage([p[i] for i in ids])
        rt, _, rh, _, rm = coverage([r[i] for i in ids if i in r])
        lines.append(
            f"| {name.replace('_', ' ')} | {len(ids)} | {tagged}/{slots} | {hits} | "
            f"{rh}/{rt} | {matched} / {rm} |"
        )
    lines.extend(
        [
            "",
            "## Evidence concentration",
            "",
            f"{sum(d.matches > 0 for d in docs)} documents from "
            f"{len({d.cik for d in docs if d.matches})} issuers supply the provisional scoring set. "
            f"{sum(d.issues['truncation'] > 0 for d in docs)} documents have cut-only spellings.",
            "",
            "| Group | Documents | Full characters | Sent characters | Estimated prompt tokens |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for name, items in (("Periodic", p.values()), ("Releases", r.values()), ("All", docs)):
        lines.append(
            f"| {name} | {len(items)} | {sum(d.full for d in items):,} | "
            f"{sum(d.sent for d in items):,} | {sum(d.tokens for d in items):,} |"
        )
    if bounds:
        low, high = map(sum, zip(*bounds, strict=True))
        tagged, _, release_hits, _, _ = coverage(r.values())
        paired_hits = sum(p[i].hits for i in r)
        balance = tagged - paired_hits - release_hits
        lines.extend(
            [
                "",
                "## Matched issuers only",
                "",
                f"{len(bounds)} pairs share {tagged} selected fields. Periodic inputs have "
                f"{paired_hits} hits and releases have {release_hits}. For each issuer with T tags, "
                "P periodic hits and R release hits, the intersection ranges from max(0, P + R - T) "
                "to min(P, R). "
                "Summing these per-issuer bounds gives the following ranges.",
                "",
                "| Location of spelling | Lower | Upper |",
                "|---|---:|---:|",
                f"| Both | {low} | {high} |",
                f"| Only periodic | {paired_hits - high} | {paired_hits - low} |",
                f"| Only release | {release_hits - high} | {release_hits - low} |",
                f"| Neither | {balance + low} | {balance + high} |",
                "",
                "These are arithmetic bounds from marginal counts. They do not measure agreement, "
                "verified availability or real-time forecasting performance.",
            ]
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.stdout.write(breakdown(sys.stdin.read()))
