#!/usr/bin/env python3
"""Recompute a yb-code-reviewer verdict and compare it with the report's last line.

Usage: check_verdict.py REPORT
Exit codes: 0 green, 1 yellow, 2 red, 3 missing, malformed or inconsistent.
Anything this cannot read exits 3, never 0. It checks the arithmetic, not the review.
"""

from __future__ import annotations

from pathlib import Path
import re
import sys

EXIT_CODES = {"GREEN": 0, "YELLOW": 1, "RED": 2}
INVALID = 3
SEVERITIES = ("Critical", "High", "Medium", "Low")
SEVERITY_NAMES = "|".join(SEVERITIES)

VERDICT = re.compile(
    r"VERDICT: (?P<colour>RED|YELLOW|GREEN) \| scope=(?P<scope>diff|files) \| "
    r"critical=(?P<critical>[0-9]+) high=(?P<high>[0-9]+) medium=(?P<medium>[0-9]+) low=(?P<low>[0-9]+) \| "
    r"unconfirmed=(?P<unconfirmed>[0-9]+) \| coverage=(?P<coverage>complete|partial)"
)
VERDICT_LIKE = re.compile(r"\W*VERDICT\s*:", re.IGNORECASE)
HEADING = re.compile(r" {0,3}#{1,6}(?:\s|$)")
MARKDOWN_PREFIX = re.compile(r"\s*(?:(?:>\s*|(?:#{1,6}|[-+*]|[0-9]+[.)])(?:\s+|$))\s*)+")
LABEL_MARKUP = re.compile(r"[*_`]+")
FINDING = re.compile(rf"### F([1-9][0-9]*) \[({SEVERITY_NAMES})\] \S.*")
FINDING_ID = re.compile(r"F[0-9]+\b", re.IGNORECASE)
BRACKETED_SEVERITY = re.compile(rf"\[\s*(?:{SEVERITY_NAMES})\b|\(\s*(?:{SEVERITY_NAMES})\s*\)", re.IGNORECASE)
SEVERITY_LABEL = re.compile(rf"(?:{SEVERITY_NAMES})\b", re.IGNORECASE)
SEVERITY_TITLE = re.compile(r"\s*(?:[:\-\u2013\u2014]|$)")
SEVERITY_ANNOTATION = re.compile(
    rf"^Severity\s*:\s*(?:{SEVERITY_NAMES})\b|\s+[-\u2013\u2014]\s+(?:{SEVERITY_NAMES})\s*(?:#+\s*)?$",
    re.IGNORECASE,
)
SECTION = re.compile(r"(Checked and fine|Coverage|Open questions)\s*(?::\s*|$)(.*)", re.IGNORECASE)
OTHER_FIELD = re.compile(
    r"(?:Location|Path / trigger|Impact|Strength \(design findings\)|Fix|Regression check|Confidence)\s*:",
    re.IGNORECASE,
)
COVERAGE_STATUS = re.compile(r"(complete|partial|incomplete)\b", re.IGNORECASE)
# Bold is optional, so a finding written without it is not skipped.
FIELD = re.compile(
    r"\s*(?:(?:[-*+]|[0-9]+[.)])\s+)?(?:[*_]{1,3}(?=(?:Provenance|Evidence)\s*[:*_])|(?=(?:Provenance|Evidence)\s*:))"
    r"(Provenance|Evidence)\s*:?[*_]*\s*:?\s*(.*)", re.IGNORECASE
)
# The value may be followed by a note, but not by the template's other choices.
NOTE = r"(?=$|\s*[(;,:.\u2013\u2014]|\s+-\s)"
VALUES = {
    "provenance": re.compile(r"(introduced|worsened|pre-existing)" + NOTE),
    "evidence": re.compile(r"(reproduced|traced|reasoned)" + NOTE),
}
# These two values lower the verdict, so their note must not claim otherwise.
CONTRADICTIONS = {
    "pre-existing": r"\b(?:introduced|worsened|made\s+worse)\b",
    "reasoned": r"\b(?:reproduced|traced)\b",
}
FENCE = re.compile(r" {0,3}(`{3,}(?=[^`]*$)|~{3,})")
FENCE_RUN = re.compile(r"`{3,}|~{3,}")
INLINE_CODE = re.compile(r"(?<!`)(`{3,})(?!`).*?(?<!`)\1(?!`)")
LIST_ITEM = re.compile(r" *(?:[-+*]|[0-9]{1,9}[.)]) {1,4}(?=\S|$)")


class ReportError(ValueError):
    pass


def outside_fences(lines: list[str]) -> list[str]:
    """Blank fenced code, so a quoted template is not read as a finding."""
    output, fence = [], None
    list_indents = []
    fence_indent = 0
    for number, text in enumerate(lines, 1):
        expanded = text.expandtabs(4)
        indent = len(expanded) - len(expanded.lstrip())
        if fence is None:
            if text.strip():
                while list_indents and list_indents[-1] > indent:
                    list_indents.pop()
            marker = FENCE.match(text)
            # Only matching backtick delimiters on the same line are inline code.
            if not marker and FENCE_RUN.search(INLINE_CODE.sub("", text)):
                raise ReportError(f"line {number}: start a code fence on its own line")
            fence = marker.group(1) if marker else None
            if fence:
                fence_indent = list_indents[-1] if list_indents else 0
            elif item := LIST_ITEM.match(expanded):
                list_indents.append(item.end())
            output.append("" if marker else text)
        else:
            if text.strip() and indent < fence_indent:
                raise ReportError(f"line {number}: close the code fence before leaving the list")
            if re.fullmatch(r" {0,3}%s{%d,}\s*" % (fence[0], len(fence)), text):
                fence = None
            elif re.fullmatch(r"\s{4,}%s{%d,}\s*" % (fence[0], len(fence)), text):
                raise ReportError(f"line {number}: closing code fence is indented too far")
            output.append("")
    if fence is not None:
        raise ReportError("a code fence is never closed")
    return output


def looks_like_finding(text: str, structural: bool) -> bool:
    """Identify finding markers on visible headings, list items and table cells."""
    if FINDING_ID.match(text) or BRACKETED_SEVERITY.match(text):
        return True
    if structural and (BRACKETED_SEVERITY.search(text) or SEVERITY_ANNOTATION.search(text)):
        return True
    severity = SEVERITY_LABEL.match(text)
    return bool(severity and (structural or SEVERITY_TITLE.match(text, severity.end())))


def note_contradicts(value: str, note: str) -> bool:
    words = CONTRADICTIONS[value]
    negated = re.compile(
        rf"\b(?:not|never|neither)(?:\s+(?:yet|be|been))?\s+{words}(?:\s+(?:or|nor)\s+{words})*",
        re.IGNORECASE,
    )
    return bool(re.search(words, negated.sub("", note), re.IGNORECASE))


def findings(lines: list[str], coverage: str) -> list[dict[str, str]]:
    found, current = [], None
    notes = []
    continuation = None
    after_blank = False
    for number, text in enumerate(lines, 1):
        if not text.strip():
            after_blank = True
            continue

        prefix = MARKDOWN_PREFIX.match(text)
        content = text[prefix.end():] if prefix else text.lstrip()
        label = LABEL_MARKUP.sub("", content)
        structural = bool(prefix) or content.startswith(("*", "_", "`"))
        section = SECTION.fullmatch(label)
        field = FIELD.match(text)
        if heading := FINDING.fullmatch(text.rstrip()):
            if heading.group(1) != str(len(found) + 1):
                raise ReportError(f"line {number}: expected finding ID F{len(found) + 1}")
            current = {"severity": heading.group(2)}
            found.append(current)
            continuation = None
        elif section:
            current = None
            continuation = None
            if section[1].lower() == "coverage":
                continuation = [section[2]]
                notes.append((number, "coverage", continuation))
        elif field:
            name = field.group(1).lower()
            stated = field.group(2).strip()
            value = VALUES[name].match(stated)
            if current is None or name in current or not value:
                raise ReportError(f"line {number}: unexpected, repeated or unknown {name}")
            current[name] = value.group(1)
            continuation = None
            if value.group(1) in CONTRADICTIONS:
                continuation = [stated[value.end():]]
                notes.append((number, value.group(1), continuation))
        elif FIELD.match(content):
            raise ReportError(f"line {number}: unsupported Provenance or Evidence format")
        elif (
            looks_like_finding(label, structural)
            or "|" in label and any(looks_like_finding(cell.strip(), True) for cell in label.split("|"))
        ):
            raise ReportError(f"line {number}: expected '### F1 [High] <title>'")
        elif HEADING.match(text):
            current = continuation = None
        elif OTHER_FIELD.match(label):
            continuation = None
        elif continuation is not None:
            # A Coverage heading can introduce a paragraph separated by a blank line.
            if not after_blank or text[0].isspace() or notes[-1][1] == "coverage":
                continuation.append(text.strip())
            else:
                continuation = None
        after_blank = False

    for number, value, parts in notes:
        if value == "coverage":
            for part in parts:
                label = LABEL_MARKUP.sub("", MARKDOWN_PREFIX.sub("", part, count=1)).lstrip()
                status = COVERAGE_STATUS.match(label)
                if status and (status[1].lower() == "complete") != (coverage == "complete"):
                    raise ReportError(f"line {number}: Coverage contradicts coverage={coverage}")
        elif note_contradicts(value, " ".join(parts)):
            raise ReportError(f"line {number}: the note contradicts {value}")
    for position, finding in enumerate(found, 1):
        if not VALUES.keys() <= finding.keys():
            raise ReportError(f"F{position}: needs one Provenance and one Evidence line")
    return found


def check(report: str) -> str:
    """Return the verdict colour, or raise ReportError."""
    lines = re.split(r"\r\n|\r|\n", report)
    while lines and not lines[-1].strip():
        lines.pop()
    visible = outside_fences(lines)
    if sum(bool(VERDICT_LIKE.match(text)) for text in visible) != 1:
        raise ReportError("expected exactly one VERDICT line")
    stated = VERDICT.fullmatch(visible[-1])
    if not stated:
        raise ReportError("the last line is not a well-formed VERDICT line")

    totals = dict.fromkeys(SEVERITIES, 0)
    unconfirmed = 0
    for finding in findings(visible[:-1], stated["coverage"]):
        in_scope = stated["scope"] == "files" or finding["provenance"] != "pre-existing"
        if not in_scope:
            continue
        if finding["evidence"] != "reasoned":
            totals[finding["severity"]] += 1
        elif finding["severity"] in ("Critical", "High"):
            unconfirmed += 1

    for severity, total in totals.items():
        claimed = int(stated[severity.lower()])
        # Low findings past the five shown are summarised, so more may be claimed.
        if claimed < total or (severity != "Low" and claimed != total):
            raise ReportError(f"{severity.lower()}={claimed}, but the finding blocks give {total}")
    if int(stated["unconfirmed"]) != unconfirmed:
        raise ReportError(f"unconfirmed={stated['unconfirmed']}, but the finding blocks give {unconfirmed}")

    if totals["Critical"] or totals["High"]:
        colour = "RED"
    elif totals["Medium"] or unconfirmed or stated["coverage"] == "partial":
        colour = "YELLOW"
    else:
        colour = "GREEN"
    if stated["colour"] != colour:
        raise ReportError(f"the report says {stated['colour']}, but the rule gives {colour}")
    return colour


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    # Every failure must exit 3: Python's own codes 1 and 2 would read as yellow and red.
    try:
        if len(arguments) != 1:
            raise ReportError("usage: check_verdict.py REPORT")
        report = Path(arguments[0]).read_text(encoding="utf-8-sig")
        colour = check(report)
        print([text for text in re.split(r"\r\n|\r|\n", report) if text.strip()][-1])
    except Exception as exc:
        print(f"check_verdict: {exc}", file=sys.stderr)
        return INVALID
    return EXIT_CODES[colour]


if __name__ == "__main__":
    raise SystemExit(main())
