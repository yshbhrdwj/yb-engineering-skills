"""Exit codes of the review verdict checker, run the way a gate runs it."""
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import process_time
import unittest

from scripts import check_verdict

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check_verdict.py"
GREEN, YELLOW, RED, INVALID = 0, 1, 2, 3



REVISION_THREE_REJECT = (
    '### 🔴 High: SQL injection',
    '### SQL injection: High',
    '- SQL injection: High',
    '### SQL injection, High',
    '### SQL injection (severity: High)',
    '- **SQL injection** (High severity)',
    'SQL injection (High severity)',
    'Severity: High',
    '- [ ] High: SQL injection',
    '### P0: SQL injection',
    '### Finding 1: High: SQL injection',
    '<h3>F1 [High] SQL injection</h3>',
    '<h3>High: SQL injection</h3>',
    '- [High: SQL injection](app.py#L3)',
    '- [High](app.py#L3) SQL injection',
    '- [High] SQL injection',
    '[F1 High: SQL injection](app.py)',
    '- `High`: SQL injection',
    '- `High` SQL injection',
    '`[High]` SQL injection',
    '**High** SQL injection',
    '- **High** SQL injection in app.py',
    'High SQL injection in app.py',
    '- High risk: SQL injection',
    'Severity High',
    'Severity = High',
    'Severity: **High**',
    'Severity — High',
    '- Risk: High',
    '- Priority: High',
    '| SQL injection | High |',
    '| Severity | High |',
    '| High | SQL injection | app.py |',
    '<b>High</b>: SQL injection',
    '<td>High</td><td>SQL injection</td>',
    'High - SQL injection',
    'High – SQL injection',
    'High | SQL injection',
    'HIGH-severity SQL injection',
    'A high-severity SQL injection in app.py',
    'High-severity: SQL injection',
    '## SQL injection [High]',
    '## P1 SQL injection',
    'SQL injection\n===== High',
    'High: SQL injection\n===',
    'Confidence: high; High: SQL injection',
    'No High findings. High: SQL injection',
    'Confidence: critical',
    'Confidence: high',
    '- High: none, except SQL injection',
    '- High: 1',
    'High: 1 SQL injection',
    '- High findings: SQL injection in app.py',
    '### Summary: High',
    '### Findings (1 High)',
    '1 High finding: SQL injection',
    'Found one High: SQL injection',
    'P1 = High SQL injection',
    'Severity mapping: P1 = High. High: SQL injection',
    'Severity mapping: SQL injection = High',
    'Coverage: partially reviewed',
    'Coverage: not complete, auth not read',
    '- **Coverage:** Partially — auth not read',
    'Coverage: incomplete',
    'Severity:\n- High',
    '&#72;igh: SQL injection',
    '1) High. SQL injection',
    '* HIGH SQL injection',
    '- ***High***: SQL injection',
    '- __High__ SQL injection',
    '- ~~High~~ SQL injection',
    '- "High": SQL injection',
    '- “High” SQL injection',
    '- High/SQL injection',
    '- High, SQL injection',
    '- High; SQL injection',
    '- High → SQL injection',
    '- High=SQL injection',
    '- High... SQL injection',
    '- sev: High',
    '- Sev High',
    '- Sev-High SQL injection',
    '- Severity-High',
    '- [x] High SQL injection',
    '- ![High](badge.svg) SQL injection',
    '- [High][1] SQL injection',
    '- <span class="x">High</span> SQL injection',
    '- Critical! SQL injection',
    '- Medium-High SQL injection',
    '- High-Critical SQL injection',
    '- hIgH: SQL injection',
    '- high: SQL injection',
    '- high severity SQL injection',
    '- severity is high',
    '- rated high: SQL injection',
    '- P0: SQL injection',
    '- P1 SQL injection',
    '- S0 - SQL injection',
    '- **P0** SQL injection',
    '| P0 | SQL injection |',
    'No Critical issues. One High.',
    'No High issues but Critical ones',
    'Zero High findings, one Medium finding',
    'P0 = Critical, SQL injection',
    'High\xa0severity SQL injection',
    'H\u200bigh: SQL injection',
    '<!-- High: SQL injection -->',
)

REVISION_THREE_ACCEPT = (
    '- **Open questions**\n- F1: is the route public?',
    'F1 and F2 were considered and dropped.',
    '- High-volume paths were checked.',
    '## High-level summary',
    'Reads `arr[high]` safely.',
    'See [Low-level driver](docs/low.md).',
    '- P0 — Critical',
    '| P0 | Critical |\n| P1 | High |',
    'P1 = High',
    'Severity mapping: P0 = Critical, P1 = High',
    '- High: none',
    'Critical: 0',
    'No Critical, High, or Medium findings.',
    'No critical/high severity issues found.',
    '- **Checked and fine:** no Critical or High findings',
    '### Summary\nNo actionable defects are supported.',
    '### Checked and fine',
    '### Open questions',
    '- **Coverage:** complete; all files read',
    'Memory use is high, but bounded.',
    'The risk is low.',
    'Two further Low findings.',
    'No Critical or High findings were found.',
    '- No high-severity issues found.',
    'No Medium findings.',
    '- P0 maps to Critical; P1 maps to High.',
    'The highest risk is the login path.',
    'Medium-sized files were skipped.',
    '`Priority.HIGH` is handled.',
    '- High: none\n- Critical: none\n- Medium: 0',
    'No findings above Low.',
    'There are no Critical findings and no High findings.',
    '| Severity | Count |\n|---|---|\n| Critical | 0 |\n| High | 0 |',
    '- critical paths were read.',
)


def finding(number, severity, provenance="introduced", evidence="traced (app.py)"):
    return (f"### F{number} [{severity}] Sample defect\n"
            f"- **Location:** app.py:{number} @ abc123\n"
            f"- **Provenance:** {provenance}\n"
            f"- **Evidence:** {evidence}\n"
            "- **Confidence:** high\n\n")


def line(colour, scope="diff", critical=0, high=0, medium=0, low=0,
         unconfirmed=0, coverage="complete"):
    return (f"VERDICT: {colour} | scope={scope} | critical={critical} high={high} "
            f"medium={medium} low={low} | unconfirmed={unconfirmed} | coverage={coverage}")


def report(*findings, last):
    return "".join(findings) + "- **Coverage:** app.py\n- **Open questions:** none\n\n" + last + "\n"


class CheckVerdictTests(unittest.TestCase):
    def run_script(self, *arguments):
        return subprocess.run([sys.executable, str(SCRIPT), *arguments],
                              capture_output=True, text=True)

    def check(self, content, expected):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "report.md"
            path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
            result = self.run_script(str(path))
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        if expected != INVALID:  # Python itself exits 2 when the script is missing.
            self.assertTrue(result.stdout.startswith("VERDICT: "), result.stdout)
        return result

    # Normal
    def test_one_high_is_red(self):
        result = self.check(report(finding(1, "High"), last=line("RED", high=1)), RED)
        self.assertEqual(result.stdout.strip(), line("RED", high=1))

    def test_one_medium_is_yellow(self):
        self.check(report(finding(1, "Medium"), last=line("YELLOW", medium=1)), YELLOW)

    def test_only_low_is_green(self):
        self.check(report(finding(1, "Low"), last=line("GREEN", low=1)), GREEN)

    def test_no_findings_is_green(self):
        self.check(report(last=line("GREEN")), GREEN)

    def test_windows_line_endings_and_a_byte_order_mark_are_accepted(self):
        content = report(finding(1, "Medium"), last=line("YELLOW", medium=1))
        self.check(b"\xef\xbb\xbf" + content.replace("\n", "\r\n").encode("utf-8"), YELLOW)

    # Security
    def test_traced_high_authorization_gap_is_red(self):
        gap = finding(1, "High", evidence="traced (views.py): no ownership check on invoice")
        self.check(report(gap, last=line("RED", high=1)), RED)

    # Edge
    def test_introduced_reasoned_critical_is_yellow(self):
        block = finding(1, "Critical", evidence="reasoned (unconfirmed)")
        self.check(report(block, last=line("YELLOW", unconfirmed=1)), YELLOW)

    def test_preexisting_reasoned_critical_in_diff_is_green(self):
        block = finding(1, "Critical", "pre-existing", "reasoned (unconfirmed)")
        self.check(report(block, last=line("GREEN")), GREEN)

    def test_preexisting_high_is_green_for_diff_and_red_for_files(self):
        block = finding(1, "High", "pre-existing")
        self.check(report(block, last=line("GREEN")), GREEN)
        self.check(report(block, last=line("RED", scope="files", high=1)), RED)

    def test_worsened_finding_counts_in_a_diff(self):
        self.check(report(finding(1, "High", "worsened"), last=line("RED", high=1)), RED)

    def test_partial_coverage_with_no_findings_is_yellow(self):
        self.check(report(last=line("YELLOW", coverage="partial")), YELLOW)

    def test_seven_low_with_five_shown_is_green(self):
        blocks = [finding(number, "Low") for number in range(1, 6)]
        self.check(report(*blocks, "Two further Low findings.\n\n", last=line("GREEN", low=7)), GREEN)

    def test_template_inside_a_code_fence_is_not_a_finding(self):
        skill = (ROOT / "codex/skills/yb-code-reviewer/SKILL.md").read_text(encoding="utf-8")
        template = skill[skill.index("```markdown"):]
        template = template[:template.index("\n```", 3) + 4]
        self.assertIn("### F1 [", template)
        fenced = template + "\n\n~~~~\n" + finding(9, "Critical") + line("RED", critical=1) + "\n~~~~\n\n"
        self.check(report(fenced, last=line("GREEN")), GREEN)

    # Failure
    def assert_invalid(self, *findings, last):
        self.check(report(*findings, last=last), INVALID)

    def test_no_verdict_line(self):
        self.assert_invalid(last="Looks fine.")

    def test_two_verdict_lines(self):
        self.assert_invalid(last=line("GREEN") + "\n\n" + line("GREEN"))

    def test_text_after_the_verdict_line(self):
        self.assert_invalid(last=line("GREEN") + "\nThanks.")

    def test_verdict_line_must_be_exact(self):
        for last in ("**" + line("GREEN") + "**", "  " + line("GREEN"), line("GREEN") + " ",
                     line("green"), line("GREEN", scope="repo"), line("GREEN", coverage="full")):
            with self.subTest(last=last):
                self.assert_invalid(last=last)

    def test_wrong_totals(self):
        self.assert_invalid(finding(1, "High"), last=line("RED", high=2))
        self.assert_invalid(finding(1, "Medium"), last=line("YELLOW", medium=1, unconfirmed=1))
        self.assert_invalid(finding(1, "Low"), last=line("GREEN"))
        self.assert_invalid(last=line("RED", critical=1))

    def test_green_with_a_high_block(self):
        self.assert_invalid(finding(1, "High"), last=line("GREEN"))
        self.assert_invalid(finding(1, "High"), last=line("GREEN", high=1))

    def test_unknown_severity(self):
        for severity in ("Blocker", "high", "Critical|High|Medium|Low"):
            with self.subTest(severity=severity):
                self.assert_invalid(finding(1, severity), last=line("GREEN"))

    def test_duplicate_or_skipped_id(self):
        self.assert_invalid(finding(1, "Low"), finding(1, "Low"), last=line("GREEN", low=2))
        self.assert_invalid(finding(2, "Low"), last=line("GREEN", low=1))

    # False-green regressions
    def test_revision_three_supplied_reject_cases(self):
        for shape in REVISION_THREE_REJECT:
            with self.subTest(shape=shape):
                self.assert_invalid(shape + "\n", last=line("GREEN"))

    def test_revision_three_supplied_accept_cases(self):
        for shape in REVISION_THREE_ACCEPT:
            with self.subTest(shape=shape):
                self.check(report(shape + "\n", last=line("GREEN")), GREEN)

    def test_revision_three_rejects_previously_exempt_wording(self):
        for shape in (
            "- Critical paths were checked.",
            "## **Critical paths**",
            "[Severity: High](https://example.test/guide) is the reference title.",
        ):
            with self.subTest(shape=shape):
                self.assert_invalid(shape + "\n", last=line("GREEN"))
        self.check(report("- critical paths were checked.\n", last=line("GREEN")), GREEN)

    def test_revision_three_scans_visible_link_and_code_text(self):
        for shape in ("[High](app.py)Sample defect", "`High`Sample defect", "&lt;High&gt; Sample defect"):
            with self.subTest(shape=shape):
                self.assert_invalid(shape + "\n", last=line("GREEN"))
        self.check(report("[Related file](docs/High(snapshot).md)\n", last=line("GREEN")), GREEN)

    def test_filled_template_accepts_each_severity_and_confidence(self):
        skill = (ROOT / "codex/skills/yb-code-reviewer/SKILL.md").read_text(encoding="utf-8")
        template = skill.split("```markdown\n", 1)[1].split("\n```", 1)[0]
        for severity, colour, expected in (
            ("Critical", "RED", RED), ("High", "RED", RED),
            ("Medium", "YELLOW", YELLOW), ("Low", "GREEN", GREEN),
        ):
            for confidence in ("high", "medium", "low"):
                with self.subTest(severity=severity, confidence=confidence):
                    block = (template.replace("Critical|High|Medium|Low", severity)
                             .replace("<one-line title>", "Sample defect")
                             .replace("introduced | worsened | pre-existing", "introduced")
                             .replace("reproduced (command) | traced (files) | reasoned (unconfirmed)",
                                      "traced (sample.py)")
                             .replace("Required (criterion) | Guideline | Heuristic", "Required (contract)")
                             .replace("high | medium | low", confidence))
                    self.check(report(block + "\n", last=line(colour, **{severity.lower(): 1})), expected)

    def test_revision_two_rejects_labels_and_unknown_headings(self):
        shapes = (
            "### 🔴 {severity}: Sample defect",
            "### Sample defect: {severity}",
            "### Sample defect, {severity}",
            "### Sample defect (severity: {severity})",
            "### Finding 1: {severity}: Sample defect",
            "<h3>{severity}: Sample defect</h3>",
            "<h3>F1 [{severity}] Sample defect</h3>",
            "#### Unexpected subsection",
            "### P0: Sample defect",
            "## S4: Sample defect",
            "# Context for F12",
            "No {severity} findings. {severity}: Sample defect",
            "- {severity}: none. Extra issue: {severity}",
            "Severity mapping: P1 = {severity}; {severity}: Sample defect",
        )
        labels = (
            "Sample defect: {severity}",
            "Sample defect ({severity} severity)",
            "Severity: {severity}",
            "[ ] {severity}: Sample defect",
            "Review uncovered a problem, {severity}, in the sample",
            "Sample defect — {severity}, verify the path",
            "Sample defect ({severity}) needs attention",
            "Sample defect [{severity}] needs attention",
            "✅ __{severity}__: Sample defect",
        )
        for severity in ("Critical", "High", "Medium", "Low"):
            for shape in (*shapes, *(wrapper.format(label=label) for label in labels
                                     for wrapper in ("{label}", "#### {label}", "- {label}",
                                                     "> > {label}", "| route | {label} |"))):
                with self.subTest(severity=severity, shape=shape):
                    self.assert_invalid(shape.format(severity=severity) + "\n", last=line("GREEN"))

    def test_revision_two_accepts_references_prose_and_explicit_exceptions(self):
        for shape in (
            "#### Open questions\n- F1: is the route public?",
            "F1 and F2 were reviewed.",
            "- High-volume routes were sampled.",
            "## High-level summary",
            "The path uses `arr[high]` and ``nums[low]``.",
            "- See [Low-level driver](https://example.test/driver).",
            "- P0 — Critical",
            "High = P1",
            "| P0 | Critical |",
            "Severity mapping: P0 maps to Critical; P1 maps to High.",
            "Severity mapping: P0 — Critical, P1 — High",
            "Severity mapping: P0: Critical; P1: High",
            "- High: none",
            "Critical: 0",
            "#### **Scope**",
            "<h4>Summary</h4>",
            "No Critical, High, or Medium findings.",
            "Without High and Medium severity issues.",
            "Zero Critical/High/Medium defects.",
            "No High nor Low findings.",
            "- No High, Medium and Low issues were found.",
        ):
            with self.subTest(shape=shape):
                self.check(report(shape + "\n", last=line("GREEN")), GREEN)

    def test_confidence_values_and_notes_inside_a_finding(self):
        for value in ("high", "MEDIUM", "low"):
            for field in ("- **Confidence:** {value}", "Confidence: {value}",
                          "Confidence: **{value}**", "- **Confidence: {value}**"):
                for note in ("", " (checked the call site)"):
                    with self.subTest(value=value, field=field, note=note):
                        block = finding(1, "High").replace("- **Confidence:** high", field.format(value=value) + note)
                        self.check(report(block, last=line("RED", high=1)), RED)

    def test_bad_confidence_fields_and_labels_in_the_note_are_rejected(self):
        for field in ("Confidence: critical", "Confidence: high; High: Sample defect",
                      "Confidence: low\n- **Confidence:** high", "Confidence: high extra words"):
            with self.subTest(field=field):
                block = finding(1, "Low").replace("- **Confidence:** high", field)
                self.assert_invalid(block, last=line("GREEN", low=1))
        self.assert_invalid("Confidence: high\n", last=line("GREEN"))
        self.assert_invalid(finding(1, "Low") + "### Summary\nConfidence: low\n", last=line("GREEN", low=1))

    def test_standalone_and_emphasised_severity_labels_are_not_prose(self):
        for text in ("- High", "**High** Sample defect", "### F1 [Low] Sample defect: High"):
            with self.subTest(text=text):
                extra = finding(1, "Low").partition("\n")[2] if text.startswith("### F1") else ""
                self.assert_invalid(text + "\n" + extra, last=line("GREEN", low=1 if extra else 0))
        self.check(report("Scope: High‑volume paths.\n", last=line("GREEN")), GREEN)

    def test_partially_reviewed_coverage_is_not_complete(self):
        for status in ("partially reviewed", "Partially — auth not read", "not complete, auth not read"):
            with self.subTest(status=status):
                text = f"- **Coverage:** {status}\n\n"
                self.check(text + line("GREEN"), INVALID)
                self.check(text + line("YELLOW", coverage="partial"), YELLOW)

    def test_filled_skill_template_keeps_each_verdict_colour(self):
        skill = (ROOT / "codex/skills/yb-code-reviewer/SKILL.md").read_text(encoding="utf-8")
        template = skill.split("```markdown\n", 1)[1].split("\n```", 1)[0]
        for severity, totals, expected in (("Low", {"low": 1}, GREEN),
                                           ("Medium", {"medium": 1}, YELLOW),
                                           ("High", {"high": 1}, RED)):
            with self.subTest(severity=severity):
                block = (template.replace("Critical|High|Medium|Low", severity)
                         .replace("<one-line title>", "Sample defect")
                         .replace("introduced | worsened | pre-existing", "introduced")
                         .replace("reproduced (command) | traced (files) | reasoned (unconfirmed)",
                                  "traced (sample.py)")
                         .replace("Required (criterion) | Guideline | Heuristic", "Required (contract)")
                         .replace("high | medium | low", "high"))
                colour = ("GREEN", "YELLOW", "RED")[expected]
                self.check(report(block + "\n", last=line(colour, **totals)), expected)

    def test_long_space_runs_scale_with_input_size(self):
        def duration(size):
            text = report("- " + " " * size + "- High" + " " * size + "x\n", last=line("GREEN"))
            start = process_time()
            try:
                check_verdict.check(text)
            except check_verdict.ReportError:
                pass  # This check measures parser cost independently of the verdict.
            return process_time() - start

        small = median(duration(4096) for _ in range(3))
        large = median(duration(16384) for _ in range(3))
        # Four times the input. CPU time, a median, and a noise floor avoid wall-clock flakiness.
        self.assertLess(large, max(0.05, 10 * small), f"CPU seconds: {small:.5f} → {large:.5f}")

    def test_noncanonical_finding_shapes_are_rejected_without_fields(self):
        for heading in (
            "### High: SQL injection",
            "### 1. High: SQL injection",
            "###### **cRiTiCaL:** Sample defect",
            "# __medium__ Sample defect",
            "#### LoW - Sample defect",
            "## Sample defect (**High**)",
            "## Sample defect — **High**",
            "- **Severity:** High",
            "> ### F1 [High] Sample defect",
            "> > ## **Critical:** Sample defect",
            ">- 1. **F1** High: Sample defect",
            "| F1 | High | SQL injection |",
            "| **Medium** | Sample defect |",
            "Route | **HIGH** | Sample defect",
            "- **HIGH:** Sample defect",
            "**F1** High: Sample defect",
        ):
            with self.subTest(heading=heading):
                self.assert_invalid(heading + "\n\n", last=line("GREEN"))

    def test_noncanonical_finding_is_rejected_with_crlf(self):
        content = report("> > | **Critical** | Sample defect |\n\n", last=line("GREEN"))
        self.check(content.replace("\n", "\r\n"), INVALID)

    def test_prose_and_severity_mapping_are_accepted(self):
        content = ("## No Critical or High findings\n"
                   "## Severity mapping\n"
                   "- P0 maps to Critical; P1 maps to High.\n"
                   "- P2 → Medium\n"
                   "- P3 → Low\n"
                   "- **Checked and fine:** no Critical or High findings\n"
                   "- **Coverage:** complete, reviewed all requested files\n"
                   "- **Open questions:** none\n\n")
        self.check(content + line("GREEN"), GREEN)

    def test_coverage_status_must_agree_with_the_verdict(self):
        for coverage in ("- **Coverage:** partial, auth not read",
                         "- **COVERAGE:**\n  **partial**, auth not read",
                         "- **Coverage:**\n  - `partial`, auth not read",
                         "## Coverage\n\nPartial: auth not read"):
            with self.subTest(coverage=coverage):
                self.check(coverage + "\n\n" + line("GREEN"), INVALID)
                self.check(coverage + "\n\n" + line("YELLOW", coverage="partial"), YELLOW)
        self.check("- **Coverage:** complete\n\n" + line("YELLOW", coverage="partial"), INVALID)

    def test_contradictory_provenance_in_notes_and_continuations(self):
        for provenance in ("pre-existing, made worse by this diff",
                           "pre-existing\n  but worsened by this diff",
                           "pre-existing\n\n  made worse by this diff",
                           "pre-existing (not only old but worsened here)",
                           "pre-existing (not introduced, but worsened)"):
            with self.subTest(provenance=provenance):
                self.assert_invalid(finding(1, "High", provenance), last=line("GREEN"))

    def test_evidence_continuation_cannot_contradict_reasoned(self):
        block = finding(1, "Critical", evidence="reasoned\n  later reproduced")
        self.assert_invalid(block, last=line("YELLOW", unconfirmed=1))

    def test_scoped_negation_in_field_notes_is_accepted(self):
        for provenance in ("pre-existing (not introduced or worsened by this diff)",
                           "pre-existing (neither introduced nor worsened here)",
                           "pre-existing (not introduced\n  or worsened by this diff)"):
            with self.subTest(provenance=provenance):
                self.check(report(finding(1, "High", provenance), last=line("GREEN")), GREEN)
        for evidence in ("reasoned (not yet reproduced)", "reasoned (could not be reproduced)"):
            with self.subTest(evidence=evidence):
                block = finding(1, "Critical", evidence=evidence)
                self.check(report(block, last=line("YELLOW", unconfirmed=1)), YELLOW)

    def test_mixed_fence_runs_on_a_list_line_cannot_hide_a_finding(self):
        for opener in ("- ``` ~~~", "- ~~~ ```", "- ```` ```", "- ~~~ ~~~"):
            with self.subTest(opener=opener):
                closer = opener.split()[1]
                snippet = f"{opener}\n  code\n  {closer}\n\n"
                self.assert_invalid(finding(1, "Low") + snippet, finding(2, "High"), snippet,
                                    last=line("GREEN", low=1))

    def test_leaving_a_list_cannot_keep_a_nested_fence_open(self):
        snippet = "1. Example\n   ```\n   code\n\n"
        self.assert_invalid(snippet, finding(1, "High"), "```\n\n", last=line("GREEN"))

    def test_fields_without_bold_are_not_skipped(self):
        fields = "- Provenance: introduced\n- Evidence: traced\n\n"
        for heading in ("### High: SQL injection", "**F1** High: SQL injection", "- F1 [High] SQL injection"):
            with self.subTest(heading=heading):
                self.assert_invalid(f"{heading}\n{fields}", last=line("GREEN"))
        for styled in ("1. Evidence: traced", "- *Evidence*: traced", "- __Evidence:__ traced"):
            with self.subTest(styled=styled):
                self.assert_invalid(styled + "\n", last=line("GREEN"))

    def test_note_contradicting_a_value_that_lowers_the_verdict(self):
        for provenance in ("pre-existing, but worsened by this diff", "pre-existing (worsened by this diff)",
                           "pre-existing; partly introduced here"):
            with self.subTest(provenance=provenance):
                self.assert_invalid(finding(1, "High", provenance), last=line("GREEN"))
        self.assert_invalid(finding(1, "High", evidence="reasoned, then reproduced (pytest)"),
                            last=line("YELLOW", unconfirmed=1))

    def test_note_denying_the_other_choice_is_accepted(self):
        self.check(report(finding(1, "High", "pre-existing (not worsened)"), last=line("GREEN")), GREEN)
        self.check(report(finding(1, "High", evidence="reasoned (not reproduced)"),
                          last=line("YELLOW", unconfirmed=1)), YELLOW)

    def test_fence_opened_mid_line_cannot_hide_a_finding(self):
        for opener in ("- ```", "- **Fix:** ```py", "> ~~~", "    ```"):
            fence = "~~~" if "~" in opener else "```"
            snippet = f"{opener}\n  code\n  {fence}\n\n"
            with self.subTest(opener=opener):
                self.assert_invalid(finding(1, "Low") + snippet, finding(2, "High"), snippet,
                                    last=line("GREEN", low=1))

    def test_deeply_indented_closing_fence_cannot_hide_a_finding(self):
        snippet = "- **Fix:**\n\n  ```\n  code\n    ```\n\n"
        later = "```\nmore\n```\n\n"
        self.assert_invalid(finding(1, "Low") + snippet, finding(2, "High"), later,
                            last=line("GREEN", low=1))

    def test_snippets_that_are_read_correctly_stay_valid(self):
        snippet = "  ```py\n      indented()\n  ```\nInline ```code``` is fine.\n\n"
        self.check(report(finding(1, "Low") + snippet, last=line("GREEN", low=1)), GREEN)

    def test_a_dash_may_introduce_the_note(self):
        for evidence in ("traced \u2014 a.py:3", "traced - a.py:3", "reproduced \u2013 pytest"):
            with self.subTest(evidence=evidence):
                self.check(report(finding(1, "High", evidence=evidence), last=line("RED", high=1)), RED)

    def test_empty_file(self):
        self.check("", INVALID)

    def test_findings_it_cannot_read_are_never_green(self):
        block = finding(1, "High")
        for name, broken in {
            "no id": block.replace("F1 ", ""),
            "wrong heading level": block.replace("###", "##"),
            "bold instead of heading": block.replace("### F1 [High] Sample defect", "**F1 [High] Sample**"),
            "no heading": block.partition("\n")[2],
            "no evidence": block.replace("- **Evidence:** traced (app.py)\n", ""),
            "no provenance": block.replace("- **Provenance:** introduced\n", ""),
            "unfilled provenance": block.replace("introduced", "introduced | worsened | pre-existing"),
            "unknown evidence": block.replace("traced", "assumed"),
            "second evidence": block.replace("- **Confidence:**", "- **Evidence:** reasoned\n- **Confidence:**"),
            "unclosed fence": "```\n" + block,
        }.items():
            with self.subTest(name=name):
                self.assert_invalid(broken, last=line("GREEN"))

    def test_undecodable_missing_and_wrong_arguments_exit_three(self):
        self.check(b"\xff\xfe\x00bad", INVALID)
        for arguments in ((), ("missing.md",), ("--help",), ("a", "b"), (str(ROOT),)):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.run_script(*arguments).returncode, INVALID)

    def test_a_number_too_long_to_parse_exits_three(self):
        self.assert_invalid(last=line("GREEN", low="9" * 5000))


if __name__ == "__main__":
    unittest.main()
