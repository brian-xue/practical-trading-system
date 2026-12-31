"""Reconcile the two public X1 reports. No SEC access, model calls or private inputs."""

from __future__ import annotations

from itertools import accumulate
from pathlib import Path
from typing import NamedTuple

from analyze_summary import parse, reconcile

RESULTS = Path(__file__).resolve().parents[3] / "docs/phase6_7/results"
HARD = ("no_table_row", "unclear_table")
OTHER_ELIGIBLE = ("provisional_match", "table_lost_despite_number_hit", "table_disagreement")
KINDS = ("periodic", "release")


class Counts(NamedTuple):
    n: int
    regex: int
    found: int
    abstain: int
    invalid: int
    quote: int
    header: int
    consistent: int


def total(rows):
    return tuple(map(sum, zip(*rows, strict=True)))


def read_tables(text):
    groups, scores = {}, {}
    for line in text.splitlines():
        if not line.startswith("| "):
            continue
        label, *cells = (s.strip() for s in line.strip("|").split("|"))
        if label in ("Group", "Method / subset"):
            continue
        values = tuple(map(int, cells))
        if min(values) < 0:
            raise ValueError("Negative count")
        if len(values) == len(Counts._fields):
            r = Counts(*values)
            if (
                label in groups
                or r.found + r.abstain + r.invalid != r.n
                or r.regex > r.n
                or not r.consistent <= r.header <= r.quote <= r.found
            ):
                raise ValueError(f"Invalid extraction counts for {label}")
            groups[label] = r
        else:
            if label in scores or len(values) != 10 or sum(values[1:]) != values[0]:
                raise ValueError(f"Invalid score counts for {label}")
            scores[label] = values
    return groups, scores


def breadth(docs, misses):
    """Minimum number of documents with a hit, placing hits in largest groups first."""
    sizes = sorted(sum(d.issues[k] for k in HARD) for d in docs)
    if not 0 <= misses <= sum(sizes):
        raise ValueError("Impossible hard-set residual")
    # Each document with zero hits consumes its entire group size in misses.
    return sum(n > misses for n in accumulate(sizes))


def analyze(preflight, luna):
    docs, base, diagnostics = parse(preflight)
    periodic, releases = reconcile(docs, base, diagnostics)
    rows, scores = read_tables(luna)
    fields = {k.split(" · ")[1]: v for k, v in base.items() if k.startswith("field_id · ") and v[1]}
    issues = {k: v for k, v in diagnostics["Issues"].items() if v}
    full = rows["All"]
    eligible = rows["Eligible spelling"]
    hard = rows["Missing or unclear table row"]
    for keys, expected in (
        (KINDS, full),
        (fields, full),
        (issues, full),
        (HARD, hard),
        (HARD + OTHER_ELIGIBLE, eligible),
    ):
        if total(rows[k] for k in keys) != expected:
            raise ValueError(f"Extraction totals disagree for {tuple(keys)}")
    if any(rows[k].n != n for k, n in issues.items()) or eligible.n != base["All"][2]:
        raise ValueError("Issue counts differ from preflight")
    for d in docs:
        if d.hits != d.matches + sum(d.issues[k] for k in HARD + OTHER_ELIGIBLE[1:]):
            raise ValueError("Unexpected eligible partition in preflight")
    if full.consistent != eligible.consistent or any(rows[k].consistent != rows[k].n for k in OTHER_ELIGIBLE):
        raise ValueError("Cannot attribute every eligible miss to the hard set")
    if scores["Regex"][0] != scores["Luna"][0] or scores["Luna"][0] != rows["provisional_match"].n:
        raise ValueError("Different scoring sets")
    scored = [k for k, v in fields.items() if v[4]]
    if any(total(scores[k] for k in keys) != scores["Luna"] for keys in (scored, KINDS)):
        raise ValueError("Inconsistent provisional scores")

    lines = []
    for kind, filings in zip(KINDS, (periodic, releases), strict=True):
        opportunities = sum(d.hits for d in filings.values())
        difficult = sum(d.issues[k] for d in filings.values() for k in HARD)
        misses = opportunities - rows[kind].consistent
        if rows[kind].n != 7 * len(filings) or scores[kind][0] != sum(d.matches for d in filings.values()):
            raise ValueError("Incorrect provisional document split")
        minimum = breadth(filings.values(), misses)
        lines.append(f"{kind}: {difficult - misses}/{difficult} hard matches across >= {minimum} documents")
    for k, v in fields.items():
        r = rows[k]
        if (
            r.n != v[1]
            or r.consistent > v[2]
            or scores.get(k, (0,))[0] != v[4]
            or total(base[kind + " · " + k] for kind in KINDS) != v
        ):
            raise ValueError(f"Field counts differ for {k}")
        lines.append(f"{k}: {r.found} found, {r.consistent}/{v[2]} eligible matched, {v[4]} scored")

    gain = full.found - full.regex
    lines.extend(
        [
            f"Coverage gain: {gain} net, {100 * gain / full.n:.1f} pp",
            f"Hard set: {hard.header}/{hard.n} with evidence, {hard.consistent}/{hard.n} consistent",
            f"Eligible: {eligible.consistent} consistent,"
            f" {eligible.found - eligible.consistent} other answers,"
            f" {eligible.abstain} abstentions, {eligible.invalid} invalid",
            f"Outside: {full.found - eligible.found} answers,"
            f" {full.abstain - eligible.abstain} abstentions, {full.invalid - eligible.invalid} invalid",
            f"Provisional: regex {scores['Regex'][1]}/{scores['Regex'][0]},"
            f" Luna {scores['Luna'][1]}/{scores['Luna'][0]}",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    print(
        analyze(
            (RESULTS / "x1_preflight_summary.md").read_text(), (RESULTS / "x1_luna_summary.md").read_text()
        )
    )
