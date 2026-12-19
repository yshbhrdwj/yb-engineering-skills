#!/usr/bin/env python3
"""Recompute a yb-code-reviewer verdict and compare it with the report's last line.

Usage: check_verdict.py REPORT
Exit codes: 0 green, 1 yellow, 2 red, 3 missing, malformed or inconsistent.
Anything this cannot read exits 3, never 0. It checks the arithmetic, not the review.
"""

from __future__ import annotations

from html import unescape
from pathlib import Path
import re
import sys
from unicodedata import category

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
HEADING = re.compile(r"(#{1,6})(?: |$)")
HTML_HEADING = re.compile(r"<h([1-6])\b[^<>]*>", re.IGNORECASE)
MARKDOWN_PREFIX = re.compile(r"(?:> *|(?:[-+*]|[0-9]+[.)]) +|\[[ xX]\] +)*")
EMPHASIS = re.compile(r"[*_]+|</?(?:strong|em|b|i)>", re.IGNORECASE)
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D]+")
HTML_TAG = re.compile(r"</?(?:a|span|div|p|strong|em|b|i|u|s|sub|sup|li|ol|ul|thead|tbody|table|tr|br|hr)(?: [^<>]*)?/?>",
                      re.IGNORECASE)
TABLE_TAG = re.compile(r"</?t[dh](?: +[^<>]*)?>", re.IGNORECASE)
LINK = re.compile(r"!?\[([^\[\]]*)\](?:(\()|\[[^\[\]]*\])")
LINK_DELIMITER = re.compile(r"\\.|[()]")
FINDING = re.compile(rf"### F([1-9][0-9]*) \[({SEVERITY_NAMES})\] (\S.*)")
PROJECT_CODE = r"\b[PS][0-4]\b"
FINDING_REFERENCE = re.compile(r"\bF[0-9]+\b", re.IGNORECASE)
HYPHENS = r"\u2010\u2011-"
DASHES = rf"\u2013\u2014{HYPHENS}"
SEVERITY_WORD = rf"(?<![\w{HYPHENS}])(?:{SEVERITY_NAMES})(?![\w{HYPHENS}])"
SEVERITY_TOKEN = rf"\b(?:{SEVERITY_NAMES})\b"
SEVERITY = re.compile(SEVERITY_WORD, re.IGNORECASE)
SERIOUS_NAMES = "|".join(SEVERITIES[:3])
CAPITAL_NAMES = rf"(?:{SERIOUS_NAMES}|{SERIOUS_NAMES.upper()})"
CAPITAL_SEVERITY = re.compile(rf"\b{CAPITAL_NAMES}\b(?![{HYPHENS}](?!(?i:{SERIOUS_NAMES})\b)\w)")
INLINE_SEVERITY = re.compile(rf"(?:\[ *)?{CAPITAL_NAMES}\b")
PROJECT_MARKER = re.compile(PROJECT_CODE, re.IGNORECASE)
EMPHASISED_SEVERITY = re.compile(rf"(?:\*+|_+)(?:{SEVERITY_NAMES})(?:\*+|_+)(?= |$)", re.IGNORECASE)
SEVERITY_LABEL = re.compile(
    rf"{SEVERITY_WORD}(?= *:| severity\b)|(?:[:,\u2013\u2014]|(?<!\w)-) *{SEVERITY_WORD}"
    rf"|\[ *{SEVERITY_WORD} *\]|\( *{SEVERITY_WORD} *\)",
    re.IGNORECASE,
)
EXPLICIT_LABEL = re.compile(
    rf"{SEVERITY_TOKEN}[{HYPHENS}](?:severity|risk|priority|impact)\b"
    rf"|\b(?:severity|priority)(?: +is +| *[=:{DASHES}] *| +){SEVERITY_TOKEN}"
    rf"|(?:^|\|) *{SEVERITY_TOKEN}(?: *[:|]| +[{DASHES}]|[{DASHES}](?!\w))",
    re.IGNORECASE,
)
ABSENT_SEVERITY = rf"{SEVERITY_TOKEN}(?:[{HYPHENS}]severity)?"
ABSENCE = re.compile(
    rf"\b(?:no|zero|without) {ABSENT_SEVERITY}"
    rf"(?:(?: *, *(?:(?:and|or|nor) )?| */ *| (?:and|or|nor) ){ABSENT_SEVERITY})*"
    r"(?: severity)? (?:findings?|issues?|defects?)\b",
    re.IGNORECASE,
)
ZERO_COUNT = re.compile(rf"{SEVERITY_WORD} *[:|] *(?:none|0)", re.IGNORECASE)
MAPPING_SEPARATOR = rf"(?: *[=:\u2192|{DASHES}] *| maps to )"
MAPPING = re.compile(
    rf"(?:{PROJECT_CODE}{MAPPING_SEPARATOR}{SEVERITY_WORD}|{SEVERITY_WORD}{MAPPING_SEPARATOR}{PROJECT_CODE})",
    re.IGNORECASE,
)
SECTION = re.compile(
    r"(Summary|Scope|Findings|Severity mapping|Checked and fine|Coverage|Open questions|Verdict)(?: *: *(.*))?",
    re.IGNORECASE,
)
OTHER_FIELD = re.compile(
    r"(?:Location|Path / trigger|Impact|Strength \(design findings\)|Fix|Regression check) *:",
    re.IGNORECASE,
)
COVERAGE_STATUS = re.compile(r"(complete|partial(?:ly)?|incomplete|not complete)\b", re.IGNORECASE)
# Bold is optional, so a finding written without it is not skipped.
FIELD = re.compile(
    r"(?:(?:[-*+]|[0-9]+[.)]) )?[*_]*(Provenance|Evidence|Confidence) *[*_]* *:[*_]* *(.*)",
    re.IGNORECASE,
)
# The value may be followed by a note, but not by the template's other choices.
NOTE = r"(?=$|\s*[(;,:.\u2013\u2014]|\s+-\s)"
VALUES = {
    "provenance": re.compile(r"(introduced|worsened|pre-existing)" + NOTE),
    "evidence": re.compile(r"(reproduced|traced|reasoned)" + NOTE),
}
CONFIDENCE = re.compile(r"[*_]*(high|medium|low)[*_]*" + NOTE, re.IGNORECASE)
# These two values lower the verdict, so their note must not claim otherwise.
CONTRADICTIONS = {
    "pre-existing": r"\b(?:introduced|worsened|made\s+worse)\b",
    "reasoned": r"\b(?:reproduced|traced)\b",
}
FENCE = re.compile(r" {0,3}(`{3,}(?=[^`]*$)|~{3,})")
FENCE_RUN = re.compile(r"`{3,}|~{3,}")
BACKTICKS = re.compile(r"`+")
LIST_ITEM = re.compile(r" *(?:[-+*]|[0-9]{1,9}[.)]) {1,4}(?=\S|$)")


class ReportError(ValueError):
    pass


def mask_inline_code(text: str, *, scan_severity: bool = False) -> str:
    """Mask matched spans, optionally keeping code that starts with a serious severity."""
    runs = list(BACKTICKS.finditer(text))
    if len(runs) < 2:
        return text
    next_run, pairs = {}, {}
    for run in reversed(runs):
        width = run.end() - run.start()
        if width in next_run:
            pairs[run.start()] = next_run[width]
        next_run[width] = run

    parts, end = [], 0
    for run in runs:
        if run.start() >= end and run.start() in pairs:
            closing = pairs[run.start()]
            code = text[run.end():closing.start()]
            visible = f" {code} " if scan_severity and INLINE_SEVERITY.match(code.lstrip()) else "\x00"
            parts.extend((text[end:run.start()], visible))
            end = closing.end()
    parts.append(text[end:])
    return "".join(parts)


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
            if not marker and FENCE_RUN.search(mask_inline_code(text)):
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


def visible_words(text: str) -> str:
    return " ".join(EMOJI.sub("", EMPHASIS.sub("", text)).split())


def decode_visible(text: str) -> str:
    text = unescape(text)
    return text if text.isascii() else "".join(char for char in text if category(char) != "Cf")


def link_text(text: str) -> str:
    """Keep Markdown link text and discard destinations, including balanced parentheses."""
    if "[" not in text:
        return text
    opening, closing = [], {}
    for mark in LINK_DELIMITER.finditer(text):
        if mark[0] == "(":
            opening.append(mark.start())
        elif mark[0] == ")" and opening:
            closing[opening.pop()] = mark.end()

    parts, end = [], 0
    for match in LINK.finditer(text):
        if match.start() < end:
            continue
        target_end = closing.get(match.start(2)) if match[2] else match.end()
        if target_end is not None:
            parts.extend((text[end:match.start()], " ", match[1], " "))
            end = target_end
    parts.append(text[end:])
    return "".join(parts)


def without_prefix(text: str) -> str:
    return text[MARKDOWN_PREFIX.match(text).end():]


def finding_marker(text: str, *, title: bool = False) -> bool:
    """Scan rendered words after removing the forms that only state counts or mappings."""
    text = " ".join(text.split())
    masked = link_text(mask_inline_code(text, scan_severity=True))
    text = visible_words(HTML_TAG.sub("", TABLE_TAG.sub("|", masked)))
    prefix, separator, mapping = text.partition(":")
    mapping_header = separator and prefix.strip().lower() == "severity mapping"
    if mapping_header:
        text = mapping.strip()
    row = text.strip("|").strip()
    if not mapping_header and ZERO_COUNT.fullmatch(row):
        return False
    if all(MAPPING.fullmatch(part.strip().removesuffix(".").rstrip()) for part in re.split(r"[,;]", row)):
        return False
    if mapping_header:
        return True
    text = ABSENCE.sub("\x00", text)
    if SEVERITY.fullmatch(text) or EMPHASISED_SEVERITY.match(masked) or SEVERITY_LABEL.search(text):
        return True
    if "|" in text and any(SEVERITY.fullmatch(cell.strip()) for cell in text.split("|")):
        return True
    # A canonical title retains the earlier extra-label check, but may use ordinary words.
    return not title and bool(CAPITAL_SEVERITY.search(text) or PROJECT_MARKER.search(text) or EXPLICIT_LABEL.search(text))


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

        raw = " ".join(decode_visible(text).split())
        content = without_prefix(raw)
        depth = 0
        if heading := HEADING.match(content):
            depth = len(heading[1])
            content = without_prefix(re.sub(r" +#+$", "", content[heading.end():]))
        elif heading := HTML_HEADING.match(content):
            depth = int(heading[1])
            content = without_prefix(re.sub(rf"</h{depth} *>\s*$", "", content[heading.end():], flags=re.I).strip())

        label = visible_words(content)
        section = SECTION.fullmatch(label)
        field = FIELD.fullmatch(raw)
        if heading := FINDING.fullmatch(text.rstrip()):
            if heading.group(1) != str(len(found) + 1):
                raise ReportError(f"line {number}: expected finding ID F{len(found) + 1}")
            if finding_marker(decode_visible(heading[3]), title=True):
                raise ReportError(f"line {number}: extra severity label in the finding title")
            current = {"severity": heading.group(2)}
            found.append(current)
            continuation = None
        elif depth >= 3 and (not section or section[2] is not None):
            raise ReportError(f"line {number}: expected a finding heading or a known section name")
        elif depth and FINDING_REFERENCE.search(visible_words(link_text(mask_inline_code(content)))):
            raise ReportError(f"line {number}: finding markers require a valid finding heading")
        elif field and field[1].lower() == "confidence":
            value = CONFIDENCE.match(field[2])
            if current is None or "confidence" in current or not value:
                raise ReportError(f"line {number}: unexpected, repeated or unknown confidence")
            if finding_marker(field[2][value.end():]):
                raise ReportError(f"line {number}: unexpected severity in the Confidence note. Use lower case for ordinary prose or reword")
            current["confidence"] = value[1]
            continuation = None
        elif finding_marker(content):
            raise ReportError(f"line {number}: unexpected severity or project code. Use lower case for ordinary prose or reword")
        elif section:
            current = None
            continuation = None
            if section[1].lower() == "coverage":
                continuation = [section[2] or ""]
                notes.append((number, "coverage", continuation))
        elif field:
            name = field[1].lower()
            stated = field[2]
            value = VALUES[name].match(stated)
            if current is None or name in current or not value:
                raise ReportError(f"line {number}: unexpected, repeated or unknown {name}")
            current[name] = value.group(1)
            continuation = None
            if value.group(1) in CONTRADICTIONS:
                continuation = [stated[value.end():]]
                notes.append((number, value.group(1), continuation))
        elif FIELD.fullmatch(content):
            raise ReportError(f"line {number}: unsupported finding field format")
        elif depth:
            current = continuation = None
        elif OTHER_FIELD.match(label):
            continuation = None
        elif continuation is not None:
            # A Coverage heading can introduce a paragraph separated by a blank line.
            if not after_blank or text[0].isspace() or notes[-1][1] == "coverage":
                continuation.append(raw)
            else:
                continuation = None
        after_blank = False

    for number, value, parts in notes:
        if value == "coverage":
            for part in parts:
                label = visible_words(without_prefix(" ".join(part.split()))).lstrip("`")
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
