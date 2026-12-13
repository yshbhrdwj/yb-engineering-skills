"""Repository-level mutation tests; all changes stay inside temporary copies."""

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPOSITORY = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("skill_validator", REPOSITORY / "scripts/validate.py")
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


class ValidateRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="yb-validation-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for platform in validator.PLATFORMS:
            shutil.copytree(REPOSITORY / platform / "skills", self.root / platform / "skills", symlinks=True)
        # Script tests add their own stubs, so shipped skill scripts must not take part.
        for shipped in self.root.glob("*/skills/*/scripts"):
            shutil.rmtree(shipped)
        shutil.copy2(REPOSITORY / "skills.json", self.root / "skills.json")
        shutil.copytree(REPOSITORY / "claude-code" / "agents", self.root / "claude-code" / "agents")
        (self.root / "START-HERE.md").write_text(validator.FOUR_CASES + "\n", encoding="utf-8")
        (self.root / "README.md").write_text(
            "# Test repository\n\n[Skill](codex/skills/yb-frontend-reviewer/SKILL.md)\n",
            encoding="utf-8",
        )

    def skill(self, platform="codex", name="yb-frontend-reviewer"):
        return self.root / platform / "skills" / name

    def assert_error(self, text):
        errors = validator.validate(self.root)
        self.assertTrue(any(text in error for error in errors), errors)

    def test_clean_tree(self):
        self.assertEqual(validator.validate(self.root), [])

    def test_missing_reference_is_reported_even_when_both_platforms_match(self):
        for platform in validator.PLATFORMS:
            (self.skill(platform) / "references/interaction-probes.md").unlink()
        self.assert_error("missing local link target 'references/interaction-probes.md'")

    def test_shared_core_drift(self):
        path = self.skill("claude-code") / "SKILL.md"
        original = path.read_text(encoding="utf-8")
        changed = original + "\nChanged instruction.\n"
        self.assertNotEqual(changed, original, "mutation target missing; update this test")
        path.write_text(changed, encoding="utf-8")
        self.assert_error("shared core differs from Codex")

    def test_platform_frontmatter_differs_without_instruction_drift(self):
        self.assertEqual(validator.validate(self.root), [])
        path = self.skill("claude-code") / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8").replace('argument-hint:', 'unused-setting:', 1), encoding="utf-8")
        self.assert_error("allowed claude-code fields")

    def test_claude_runtime_fields_cannot_leak_into_codex(self):
        path = self.skill() / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8").replace("---\n", "---\ncontext: fork\n", 1), encoding="utf-8")
        self.assert_error("allowed codex fields")

    def test_openbot_edition_matches_codex_and_keeps_spec_frontmatter(self):
        path = self.skill("openbot") / "SKILL.md"
        original = path.read_text(encoding="utf-8")
        changed = original + "\nChanged instruction.\n"
        self.assertNotEqual(changed, original, "mutation target missing; update this test")
        path.write_text(changed, encoding="utf-8")
        self.assert_error("openbot/skills/yb-frontend-reviewer/SKILL.md: shared core differs from Codex")
        # OpenBot requires only name/description; Claude fork fields and Codex UI metadata stay out.
        path.write_text(original.replace("---\n", "---\ncontext: fork\n", 1), encoding="utf-8")
        self.assert_error("allowed openbot fields")
        (self.skill("openbot") / "agents").mkdir()
        self.assert_error("unexpected skill directory")

    def test_claude_reviewers_must_run_in_foreground_read_only_agent(self):
        path = self.skill("claude-code", "yb-code-reviewer") / "SKILL.md"
        original = path.read_text(encoding="utf-8")
        for before, after in [("context: fork", "context: inline"),
                              ("agent: yb-reviewer", "agent: general-purpose"),
                              ("background: false", "background: true"),
                              ("background: false", 'background: "false"')]:
            with self.subTest(after=after):
                path.write_text(original.replace(before, after, 1), encoding="utf-8")
                self.assert_error("reviewers require")

    def test_frontend_reviewer_keeps_browser_capable_fork_without_permission_grants(self):
        path = self.skill("claude-code") / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8").replace("agent: yb-ui-reviewer", "agent: Explore", 1), encoding="utf-8")
        self.assert_error("agent: yb-ui-reviewer")

    def test_discovery_descriptions_cannot_drift_between_hosts(self):
        path = self.skill("claude-code") / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8").replace("description: ", "description: Different wording. ", 1), encoding="utf-8")
        self.assert_error("description differs from Codex")

    def test_reference_drift(self):
        path = self.skill("claude-code") / "references/interaction-probes.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nA platform-specific change.\n", encoding="utf-8")
        self.assert_error("reference differs or is missing between platforms")

    def test_exact_skill_inventory(self):
        self.skill().rename(self.skill().with_name("yb-renamed-reviewer"))
        self.assert_error("missing expected skill directory")
        self.assert_error("unexpected entry")

    def test_frontmatter_name_and_description(self):
        path = self.skill() / "SKILL.md"
        text = path.read_text(encoding="utf-8").replace("name: yb-frontend-reviewer", "name: Invalid_Name", 1)
        lines = text.splitlines()
        lines[2] = "description: " + "x" * 201
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assert_error("frontmatter name must match")
        self.assert_error("200-character portable limit")

    def test_integration_footer_cannot_come_back(self):
        for platform, title in [("codex", "Codex"), ("claude-code", "Claude Code"), ("openbot", "OpenBot")]:
            path = self.skill(platform) / "SKILL.md"
            path.write_text(path.read_text(encoding="utf-8") + f"\n## {title} integration\n\nText.\n", encoding="utf-8")
        self.assert_error("host integration footers were removed")

    def test_frontmatter_rejects_yaml_nonstrings_and_decoded_controls(self):
        path = self.skill() / "SKILL.md"
        original = path.read_text(encoding="utf-8")
        for value, expected in [('null', 'ambiguous YAML scalar'),
                                ('Review: code', 'ambiguous YAML scalar'),
                                ('"\\u0000"', 'nonempty single-line string')]:
            with self.subTest(value=value):
                lines = original.splitlines()
                lines[2] = "description: " + value
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                self.assert_error(expected)

    def add_metadata_block(self, block):
        path = self.skill() / "agents/openai.yaml"
        path.write_text(path.read_text(encoding="utf-8") + block, encoding="utf-8")

    def test_metadata_accepts_a_codex_invocation_policy(self):
        for value in ("false", "true"):
            with self.subTest(value=value):
                self.setUp()
                self.add_metadata_block(f"policy:\n  allow_implicit_invocation: {value}\n")
                self.assertEqual(validator.validate(self.root), [])

    def test_metadata_rejects_a_malformed_invocation_policy(self):
        cases = (
            ('policy:\n  allow_implicit_invocation: "false"\n', "unquoted true or false"),
            ("policy:\n  allow_implicit_invocation: no\n", "unquoted true or false"),
            ("policy:\n  allow_implicit: false\n", "unquoted true or false"),
            ("policy:\n  allow_implicit_invocation: false\n  allow_implicit_invocation: true\n",
             "duplicate policy field"),
            ("policy:\n", "policy mapping is empty"),
            ("policy:\n  allow_implicit_invocation: false\npolicy:\n", "duplicate policy mapping"),
        )
        for block, message in cases:
            with self.subTest(block=block):
                self.setUp()
                self.add_metadata_block(block)
                self.assert_error(message)

    def test_metadata_must_invoke_its_skill(self):
        path = self.skill() / "agents/openai.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace("$yb-frontend-reviewer", "$yb-software-engineer"), encoding="utf-8")
        self.assert_error("default_prompt must explicitly invoke $yb-frontend-reviewer")

    def test_metadata_rejects_duplicate_unquoted_and_short_fields(self):
        path = self.skill() / "agents/openai.yaml"
        path.write_text('interface:\n  display_name: "First"\n  display_name: "Second"\n'
                        '  short_description: "tiny"\n  default_prompt: unquoted\n', encoding="utf-8")
        self.assert_error("duplicate interface field")
        self.assert_error("JSON-quoted string")
        self.assert_error("25–64 characters")

    def test_docs_links_and_heading_anchors(self):
        (self.root / "Guide with spaces.md").write_text("# Guide\n\n## Details\n\n## Details\n", encoding="utf-8")
        path = self.root / "README.md"
        path.write_text('# Readme\n[guide](<Guide with spaces.md#details-1>)\n'
                        '[reference][guide]\n[guide]: Guide%20with%20spaces.md#details\n'
                        '`[not a link](missing.md)`\n```md\n[example](also-missing.md)\n```\n', encoding="utf-8")
        self.assertEqual(validator.validate(self.root), [])
        path.write_text(path.read_text(encoding="utf-8") + "\n[bad](Guide%20with%20spaces.md#absent)\n", encoding="utf-8")
        self.assert_error("unknown heading anchor")

    def test_docs_missing_and_escaping_links(self):
        (self.root / "README.md").write_text("[missing](absent.md)\n[outside](../outside.md)\n", encoding="utf-8")
        self.assert_error("missing local link target")
        self.assert_error("local link escapes the repository")

    def test_malformed_local_link_is_an_error_not_an_exception(self):
        (self.root / "README.md").write_text("[invalid](bad%00path.md)\n", encoding="utf-8")
        self.assert_error("invalid local link")

    def test_binary_and_unexpected_payloads(self):
        (self.skill() / "references/payload.md").write_bytes(b"\x00binary")
        (self.skill() / "payload.zip").write_bytes(b"PK\x03\x04")
        self.assert_error("binary/control-byte payload")
        self.assert_error("unexpected skill payload")

    def test_symlink_is_rejected_without_following_it(self):
        target = self.root / "outside.md"
        target.write_text("# Not a packaged reference\n", encoding="utf-8")
        link = self.skill() / "references/linked.md"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlink creation unavailable: {exc}")
        self.assert_error("symlinks are not allowed")

    def test_cli_has_actionable_nonzero_exit(self):
        (self.skill() / "agents/openai.yaml").unlink()
        result = subprocess.run(
            [sys.executable, str(REPOSITORY / "scripts/validate.py"), "--root", str(self.root)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("yb-frontend-reviewer/agents/openai.yaml", result.stderr)
        self.assertIn("missing readable Codex display metadata", result.stderr)

    # Manifest-driven inventory

    def manifest(self):
        return json.loads((self.root / "skills.json").read_text(encoding="utf-8"))

    def write_manifest(self, value):
        (self.root / "skills.json").write_text(json.dumps(value), encoding="utf-8")

    def add_skill(self, name):
        for platform in validator.PLATFORMS:
            folder = self.skill(platform, name)
            shutil.copytree(self.skill(platform, "yb-merge-pr"), folder)
            for path in [folder / "SKILL.md", folder / "agents/openai.yaml"]:
                if path.is_file():
                    path.write_text(path.read_text(encoding="utf-8").replace("yb-merge-pr", name), encoding="utf-8")

    def test_manifest_adds_a_skill_without_a_code_change(self):
        self.add_skill("yb-example-added-skill")
        self.assert_error("unexpected entry")
        value = self.manifest()
        value["skills"]["yb-example-added-skill"] = {}
        self.write_manifest(value)
        self.assertEqual(validator.validate(self.root), [])

    def test_manifest_problems_are_reported_not_raised(self):
        original = self.manifest()
        (self.root / "skills.json").write_text("{", encoding="utf-8")
        self.assert_error("skills.json: invalid manifest")
        (self.root / "skills.json").unlink()
        self.assert_error("skills.json: required regular file is missing")
        for value, expected in [
                ([], "expected a skills object"),
                ({"skills": {}}, "expected a skills object"),
                ({**original, "extra": 1}, "unknown manifest key"),
                ({**original, "skills": {**original["skills"], "Bad_Name": {}}}, "invalid skill name"),
                ({**original, "skills": {**original["skills"], "yb-merge-pr": {"typo": True}}}, "unknown entry key"),
                ({**original, "four_cases_documents": ["../outside.md"]}, "repository-relative")]:
            with self.subTest(expected=expected):
                self.write_manifest(value)
                self.assert_error(expected)

    # Official Claude Code frontmatter fields

    def add_frontmatter(self, line, platform="claude-code", name="yb-product-strategist"):
        path = self.skill(platform, name) / "SKILL.md"
        original = path.read_text(encoding="utf-8")
        path.write_text(original.replace("---\n", f"---\n{line}\n", 1), encoding="utf-8")
        return path, original

    def test_official_claude_fields_are_accepted(self):
        for line in ["disable-model-invocation: true", "user-invocable: false", "effort: high",
                     "shell: bash", 'when_to_use: "When landing a PR"', "arguments: number",
                     "paths: src/", 'disallowed-tools: "Write, Edit"', "license: MIT"]:
            self.add_frontmatter(line)
        self.assertEqual(validator.validate(self.root), [])

    def test_official_field_types_are_enforced(self):
        for line, expected in [
                ('disable-model-invocation: "true"', "disable-model-invocation must be an unquoted true or false"),
                ("disable-model-invocation: yes", "disable-model-invocation must be an unquoted true or false"),
                ("user-invocable: maybe", "user-invocable must be an unquoted true or false"),
                ("effort: extreme", "effort must be one of"),
                ("shell: zsh", "shell must be one of"),
                ("compatibility: " + "x" * 501, "compatibility exceeds 500 characters")]:
            with self.subTest(line=line):
                path, original = self.add_frontmatter(line)
                self.assert_error(expected)
                path.write_text(original, encoding="utf-8")

    def test_claude_only_fields_and_policy_fields_stay_rejected(self):
        for platform in ("codex", "openbot"):
            path, original = self.add_frontmatter('disable-model-invocation: "true"', platform)
            self.assert_error(f"allowed {platform} fields")
            path.write_text(original, encoding="utf-8")
        for line in ["model: opus", "allowed-tools: Bash", "made-up-field: x"]:
            with self.subTest(line=line):
                path, original = self.add_frontmatter(line)
                self.assert_error("allowed claude-code fields")
                path.write_text(original, encoding="utf-8")

    # Canonical four-state sentence

    def test_four_cases_sentence_must_be_verbatim_in_each_edition(self):
        for name in ("yb-code-reviewer", "yb-qa-engineer", "yb-software-engineer", "yb-solution-architect"):
            with self.subTest(name=name):
                originals = {}
                for platform in validator.PLATFORMS:
                    path = self.skill(platform, name) / "SKILL.md"
                    originals[path] = path.read_text(encoding="utf-8")
                    self.assertIn(validator.FOUR_CASES, originals[path])
                    path.write_text(originals[path].replace("**two at once**", "**two at a time**"), encoding="utf-8")
                self.assert_error(f"{name}/SKILL.md: missing the canonical four-case sentence")
                for path, text in originals.items():
                    path.write_text(text, encoding="utf-8")

    def test_four_cases_sentence_must_be_verbatim_in_listed_documents(self):
        (self.root / "START-HERE.md").write_text("Check two at once.\n", encoding="utf-8")
        self.assert_error("START-HERE.md: missing the canonical four-case sentence")

    # Reviewer agents
    def edit_agent(self, name, old, new):
        path = self.root / "claude-code" / "agents" / f"{name}.md"
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, "mutation target missing; update this test")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def test_reviewer_agent_file_must_exist_and_match_its_name(self):
        self.edit_agent("yb-reviewer", "name: yb-reviewer", "name: other")
        self.assert_error("agent name must match the file")
        (self.root / "claude-code/agents/yb-reviewer.md").unlink()
        self.assert_error("missing reviewer agent definition")

    def test_reviewer_agents_cannot_regain_edit_tools(self):
        for name, old, new in (("yb-reviewer", "tools: Read, ", "tools: Edit, Read, "),
                               ("yb-reviewer", "tools: Read, Grep, Glob, Bash, WebFetch, WebSearch\n", ""),
                               ("yb-ui-reviewer", "Edit, Write, NotebookEdit, Agent", "Edit, Agent")):
            with self.subTest(name=name, new=new):
                path = self.root / "claude-code" / "agents" / f"{name}.md"
                original = path.read_text(encoding="utf-8")
                self.edit_agent(name, old, new)
                self.assert_error("reviewer agents must not have Edit, Write or NotebookEdit")
                path.write_text(original, encoding="utf-8")

    # Skill scripts

    def add_script(self, relative, text="print(1)\n", name="yb-web-design-system", platforms=None):
        for platform in platforms or validator.PLATFORMS:
            path = self.skill(platform, name) / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def test_python_and_shell_scripts_are_allowed_in_any_skill(self):
        self.add_script("scripts/contrast.py")
        self.add_script("scripts/sweep-web.sh", "#!/bin/sh\n")
        self.add_script("scripts/check.py", name="yb-merge-pr")
        self.add_script("scripts/__pycache__/contrast.cpython-312.pyc", "cache", platforms=["codex"])
        self.assertEqual(validator.validate(self.root), [])

    def test_other_script_payloads_are_rejected(self):
        for relative, expected in [("scripts/run.js", "unexpected skill payload"),
                                   ("scripts/data.md", "unexpected skill payload"),
                                   ("scripts/nested/a.py", "unexpected skill directory")]:
            with self.subTest(relative=relative):
                self.add_script(relative)
                self.assert_error(expected)
                shutil.rmtree(self.skill("codex", "yb-web-design-system") / "scripts")
                shutil.rmtree(self.skill("claude-code", "yb-web-design-system") / "scripts")
                shutil.rmtree(self.skill("openbot", "yb-web-design-system") / "scripts")

    def test_scripts_must_match_across_editions(self):
        self.add_script("scripts/sweep-web.sh", "#!/bin/sh\n")
        self.add_script("scripts/sweep-web.sh", "#!/bin/sh\nexit 1\n", platforms=["openbot"])
        self.assert_error("sweep-web.sh: script differs or is missing between platforms")
        (self.skill("openbot", "yb-web-design-system") / "scripts/sweep-web.sh").unlink()
        self.assert_error("sweep-web.sh: script differs or is missing between platforms")

    def test_shared_contrast_copies_must_be_equal(self):
        self.add_script("scripts/contrast.py", "A = 1\n")
        self.assertEqual(validator.validate(self.root), [])
        self.add_script("scripts/contrast.py", "A = 2\n", name="yb-mobile-design-system")
        self.assert_error("copies of scripts/contrast.py must be identical")


if __name__ == "__main__":
    unittest.main()
