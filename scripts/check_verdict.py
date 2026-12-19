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

VERDICT = re.compile(
    r"VERDICT: (?P<colour>RED|YELLOW|GREEN) \| scope=(?P<scope>diff|files) \| "
    r"critical=(?P<critical>[0-9]+) high=(?P<high>[0-9]+) medium=(?P<medium>[0-9]+) low=(?P<low>[0-9]+) \| "
    r"unconfirmed=(?P<unconfirmed>[0-9]+) \| coverage=(?P<coverage>complete|partial)"
)
VERDICT_LIKE = re.compile(r"\W*VERDICT\s*:", re.IGNORECASE)
HEADING = re.compile(r" {0,3}#{1,6}(?:\s|$)")
FINDING_LIKE = re.compile(
    r" {0,3}(?:#{1,6}\s*(?:\*\*)?(?:F[0-9]+\b|.*\[\s*(?:%s)\b)|(?:\*\*|__)?F[0-9]+\s*\[)"
    % "|".join(SEVERITIES), re.IGNORECASE
)
FINDING = re.compile(r"### F([1-9][0-9]*) \[(%s)\] \S.*" % "|".join(SEVERITIES))
SECTION_END = re.compile(r"\s*[-*] \*\*(?:Checked and fine|Coverage|Open questions)")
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
    "pre-existing": re.compile(r"(?<!not )(?<!never )\b(?:introduced|worsened)\b", re.IGNORECASE),
    "reasoned": re.compile(r"(?<!not )(?<!never )\b(?:reproduced|traced)\b", re.IGNORECASE),
}
FENCE = re.compile(r" {0,3}(`{3,}(?=[^`]*$)|~{3,})")
FENCE_RUN = re.compile(r"`{3,}|~{3,}")


class ReportError(ValueError):
    pass


def outside_fences(lines: list[str]) -> list[str]:
    """Blank fenced code, so a quoted template is not read as a finding."""
    output, fence = [], None
    for number, text in enumerate(lines, 1):
        if fence is None:
            marker = FENCE.match(text)
            # A fence opened mid-line or indented further would pair up wrongly.
            if not marker and len(FENCE_RUN.findall(text)) % 2:
                raise ReportError(f"line {number}: start a code fence on its own line")
            fence = marker.group(1) if marker else None
            output.append("" if marker else text)
        else:
            if re.fullmatch(r" {0,3}%s{%d,}\s*" % (fence[0], len(fence)), text):
                fence = None
            elif re.fullmatch(r"\s{4,}%s{%d,}\s*" % (fence[0], len(fence)), text):
                raise ReportError(f"line {number}: closing code fence is indented too far")
            output.append("")
    if fence is not None:
        raise ReportError("a code fence is never closed")
    return output


def findings(lines: list[str]) -> list[dict[str, str]]:
    found, current = [], None
    for number, text in enumerate(lines, 1):
        if HEADING.match(text) or FINDING_LIKE.match(text):
            current = None
            if FINDING_LIKE.match(text):
                heading = FINDING.fullmatch(text.rstrip())
                if not heading:
                    raise ReportError(f"line {number}: expected '### F1 [High] <title>'")
                if heading.group(1) != str(len(found) + 1):
                    raise ReportError(f"line {number}: expected finding ID F{len(found) + 1}")
                current = {"severity": heading.group(2)}
                found.append(current)
        elif SECTION_END.match(text):
            current = None
        elif field := FIELD.match(text):
            name = field.group(1).lower()
            stated = field.group(2).strip()
            value = VALUES[name].match(stated)
            if current is None or name in current or not value:
                raise ReportError(f"line {number}: unexpected, repeated or unknown {name}")
            contradiction = CONTRADICTIONS.get(value.group(1))
            if contradiction and contradiction.search(stated, value.end()):
                raise ReportError(f"line {number}: the note contradicts {value.group(1)}")
            current[name] = value.group(1)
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
    for finding in findings(visible[:-1]):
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
