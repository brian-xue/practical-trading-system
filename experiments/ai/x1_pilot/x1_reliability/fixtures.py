"""Constructed diagnostics. These contain no filing or model material."""

from __future__ import annotations

import luna_score
from common_edgar import html_to_text

from .reader import expected, read, validate
from .windows import FIELDS, norm, parse

REV, NET, EPS, OCF, CASH, DEBT, SHARES = FIELDS
LABELS = dict(
    zip(
        FIELDS,
        (
            "Revenue",
            "Net income attributable to the parent",
            "Diluted EPS",
            "Net cash provided by operating activities",
            "Cash and cash equivalents",
            "Long-term debt, noncurrent",
            "Common shares outstanding",
        ),
        strict=True,
    )
)
END = "2026-06-30"
DATE = "June 30, 2026"
DAY = "Three months ended " + DATE
OLD = "Three months ended June 30, 2025"
YTD = "Six months ended " + DATE


def heading(fid, annual=False):
    if fid in (CASH, DEBT, SHARES):
        return "As of " + DATE
    return "Year ended " + DATE if annual else (YTD if fid == OCF else DAY)


def title(fid):
    section = (
        "Balance Sheets"
        if fid in (CASH, DEBT, SHARES)
        else ("Statements of Cash Flows" if fid == OCF else "Statements of Income")
    )
    unit = "shares in millions" if fid == SHARES else "in millions except per share data"
    return f"Consolidated {section} ({unit})"


def table(name, columns, label, values, extra=""):
    return (
        f"<table><caption>{name}</caption><tr><th></th>"
        + "".join(f"<th>{v}</th>" for v in columns)
        + "</tr>"
        + extra
        + f"<tr><td>{label}</td>"
        + "".join(f"<td>{v}</td>" for v in values)
        + "</tr></table>"
    )


def trap(
    tag,
    fid=REV,
    *,
    row=None,
    caption=None,
    target=None,
    headers=None,
    values=("120",),
    cite=None,
    before="",
    after="",
    good=False,
    unit=None,
):
    actual = target or heading(fid)
    name = caption or title(fid)
    label = row or LABELS[fid]
    raw = before + table(name, headers or [actual], label, values) + after
    text = html_to_text(raw)
    quote = cite or " ".join((label, *values))
    item = dict(
        status="found",
        value=120,
        unit=unit or ("shares_millions" if fid == SHARES else ("USD" if fid == EPS else "USD_millions")),
        quote=quote,
        header=actual,
        period="Q2FY2026",
        basis=expected(fid, "10-Q"),
    )
    # Construct the coincidence explicitly. This mock amount goes only to the old check.
    ref = dict(
        doc_id="example",
        kind="periodic",
        issue="no_table_row",
        eligible=True,
        field_id=fid,
        review="verify",
        periodic_form="10-Q",
        prediction={"status": "not_stated"},
        candidate=dict(fy=2026, fp="Q2", value=120, unit=item["unit"]),
        regex_score={"outcome": "unscored"},
    )
    old = luna_score.assess(ref, item, text, norm(text))["traceable_candidate"]
    cells = read(parse(raw), text, "10-Q", END, "Q2")[fid]
    flags = validate(cells, fid, item, text, "10-Q", "Q2FY2026")
    return dict(example=tag, valid=good, old_agrees=old, new_flags=flags)


def challenges():
    return [
        trap("same-date YTD column", headers=[DAY, YTD], values=("75", "120")),
        trap("comparative year", headers=[DAY, OLD], values=("99", "120")),
        trap("wrong quarter", target="Three months ended March 31, 2026"),
        trap("quarter for YTD", OCF, target=DAY),
        trap("annual for quarter", target="Year ended " + DATE),
        trap("adjusted heading", EPS, caption="Adjusted " + title(EPS)),
        trap("consolidated before minority interest", NET, row="Net income"),
        trap("scale lives outside quote", caption=title(REV).replace("millions", "thousands")),
        trap("share unit in heading", caption=title(SHARES)),
        trap("current maturity", DEBT, row="Current portion of long-term debt"),
        trap("weighted average", SHARES, row="Weighted average shares outstanding"),
        trap("unrelated expense", row="Research expenses"),
        trap("detached date", headers=[OLD], before=f"<p>{DAY}</p>" + "<p>x</p>" * 4),
        trap("orphan narrative", cite="Marketing 120", before="<p>Marketing 120</p>"),
        trap("footnote redefines scope", after="<p>Note 3. Revenue above is segment-only.</p>"),
        *(trap("valid " + fid, fid, good=True) for fid in FIELDS),
        trap("valid repeat across years", headers=[DAY, OLD], values=("120", "120"), good=True),
        trap(
            "valid highlights table", row="Net sales", caption="Quarterly highlights in millions", good=True
        ),
    ]


def padding(n):
    # Long, non-financial sections. Distinct paragraphs exercise packing.
    return "".join(f"<p>Section {i}. " + "Facilities and property. " * 35 + "</p>" for i in range(n))


def documents():
    """Eight artificial inputs. Omitted, duplicated, adjusted and orphan tables are intentional."""
    for idx, (issuer, form, variant) in enumerate(
        (
            ("S1", "10-Q", "late"),
            ("S1", "8-K", "short"),
            ("S2", "10-Q", "oversize"),
            ("S2", "8-K", "omitted"),
            ("S3", "10-K", "duplicates"),
            ("S3", "8-K", "prior_first"),
            ("S4", "10-Q", "orphan"),
            ("S4", "8-K", "footnote"),
            ("S5", "10-Q", "early_oversize"),
            ("S5", "8-K", "narrative"),
        )
    ):
        annual = issuer == "S3"
        kind = "release" if form == "8-K" else "periodic"
        doc = dict(
            doc_id=f"synthetic{idx}",
            cik=issuer,
            kind=kind,
            form=form,
            report_end=END,
            periodic_form="10-K" if annual else "10-Q",
            ticker=issuer,
            variant=variant,
        )
        raw = "<h2>Results</h2><p>FY2026</p>" if annual else "<h2>Results</h2><p>Q2 FY2026</p>"
        raw += "<p>Note 1. Customer concentration and substantial doubt are discussed in the notes.</p>"
        raw += "<ix:hidden><p>Hidden segment</p></ix:hidden>"
        if variant == "late":
            raw += padding(100)
        if variant == "duplicates":
            raw += table("Adjusted " + title(REV), [heading(REV, True)], "Adjusted revenue", ["811"]) * 600
        truth = {}
        for j, field in enumerate(FIELDS):
            if variant == "narrative":
                raw += "<p>See the accompanying release for details of " + LABELS[field] + ".</p>"
                continue
            if variant == "omitted" and field in (DEBT, OCF, SHARES):
                continue
            now = heading(field, annual)
            headers = [now, now.replace("2026", "2025")]
            values = [str(110 + 10 * idx + j), str(50 + j)]
            value = int(values[0])
            if variant == "prior_first":
                values.reverse()
                headers.reverse()
            extra = ""
            if variant == "oversize" and field == NET:
                extra = "".join(
                    f"<tr><td>Other expense line {i}</td><td>31</td><td>18</td></tr>" for i in range(3400)
                )
            label = LABELS[field]
            block = table(title(field), headers, label, values, extra)
            if variant == "early_oversize" and field == REV:
                block = block.replace(
                    "</table>", "<tr><td>Other expenses</td><td>32</td><td>70</td></tr>" * 4000 + "</table>"
                )
            if variant == "footnote" and field == REV:
                raw += block + "<p>Note 3. These amounts are only for the eastern business.</p>"
                continue
            if variant == "orphan" and field == OCF:
                # Separate table on the following page. No repeated header.
                raw += block.replace("<tr><td>Net cash", "</table><p>continued</p><table><tr><td>Net cash")
                continue
            if variant == "late" and field == CASH:
                raw += padding(115)
            raw += block
            truth[field] = dict(
                value=value * (1 if field == EPS else 10**6),
                head=title(field) + " " + " ".join(headers),
                line=label + " " + " ".join(values),
            )
        raw += "<p>Note 9. Outlook and guidance. Management reaffirmed the outlook.</p>"
        yield doc, raw, truth
