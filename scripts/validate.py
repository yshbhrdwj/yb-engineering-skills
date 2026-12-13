#!/usr/bin/env python3
"""Validate this repository's authored skill format using only the standard library.

This is deliberately not a general YAML or CommonMark parser. Frontmatter uses
flat plain/JSON-quoted strings and explicitly typed Claude fields; openai.yaml uses one interface mapping with three
JSON-quoted strings and an optional policy mapping with one boolean. Markdown checks cover inline/reference links and ordinary
GitHub heading anchors, ignoring fenced and inline code. Remote URLs are not fetched.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit


MANIFEST = "skills.json"
MANIFEST_KEYS = {"skills", "four_cases_documents", "identical_scripts"}
ENTRY_KEYS = {"reviewer_agent", "four_cases"}
SKILL_NAME = re.compile(r"yb-[a-z0-9]+(?:-[a-z0-9]+)*")
# Claude Code SKILL.md fields from https://code.claude.com/docs/en/skills (checked 2026-12-12).
# name and description are checked for every platform. Left out on purpose: model and
# allowed-tools (this pack pins no model and pre-approves no tool) and the map-valued hooks
# and metadata, which this flat frontmatter parser cannot read.
BOOLEAN = "boolean"
STRING = "string"
CLAUDE_FIELDS = {
    "agent": STRING, "argument-hint": STRING, "arguments": STRING, "background": BOOLEAN,
    "compatibility": STRING, "context": ("fork",), "disable-model-invocation": BOOLEAN,
    "disallowed-tools": STRING, "effort": ("low", "medium", "high", "xhigh", "max"),
    "license": STRING, "paths": STRING, "shell": ("bash", "powershell"),
    "user-invocable": BOOLEAN, "when_to_use": STRING,
}
PLATFORMS = ("codex", "claude-code", "openbot")
# Agent types built into Claude Code; any other reviewer_agent needs a file in claude-code/agents/.
BUILTIN_AGENTS = {"Explore", "Plan", "general-purpose"}
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit"}
FOUR_CASES = (
    "For stateful behaviour check four cases: **two at once** (concurrent operations on the same "
    "state), **old meets new** (mixed versions of code, clients, schema, cache or data), **fails "
    "halfway** (partial side effects, then retry) and **past the edge** (the first item beyond a "
    "cap, page, batch or period)."
)
FOOTER_HEADING = re.compile(r"^## (?:Codex|Claude Code|OpenBot) integration\s*$", re.MULTILINE)
SCRIPT_SUFFIXES = {".py", ".sh"}
SKIP_DIRECTORIES = {".git", ".venv", "venv", "node_modules", "__pycache__"}
INLINE_LINK = re.compile(
    r"!?\[(?:\\.|[^\]\\\n])*\]\(\s*"
    r"(?P<target><[^>\n]*>|(?:\\.|[^\s()\\]|\([^()\n]*\))*)"
    r"(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^\n)]*\)))?\s*\)"
)
REFERENCE_DEFINITION = re.compile(
    r"^ {0,3}\[([^\]\n]+)\]:\s*(<[^>\n]*>|\S+)", re.MULTILINE
)
REFERENCE_USE = re.compile(r"!?\[([^\]\n]+)\]\[([^\]\n]*)\]")


def without_fences(text: str) -> str:
    """Blank fenced-code contents, preserving line numbers for diagnostics."""
    output = []
    fence = None
    for line in text.splitlines(keepends=True):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence is None and marker:
            fence = marker.group(1)
            output.append("\n" if line.endswith("\n") else "")
        elif fence is not None:
            if re.match(r"^ {0,3}" + re.escape(fence[0]) +
                        "{" + str(len(fence)) + r",}\s*$", line):
                fence = None
            output.append("\n" if line.endswith("\n") else "")
        else:
            output.append(line)
    return "".join(output)


def markdown_anchors(text: str) -> set[str]:
    """Resolve ordinary authored headings, duplicate headings, and explicit IDs."""
    text = without_fences(text)
    anchors = set(re.findall(r"\b(?:id|name)=[\"']([^\"']+)[\"']", text))
    used = set()
    lines = text.splitlines()
    for index, line in enumerate(lines):
        heading = re.match(r"^ {0,3}#{1,6}\s+(.+?)(?:\s+#+)?\s*$", line)
        title = heading.group(1) if heading else None
        if title is None and index + 1 < len(lines) and line.strip():
            if re.fullmatch(r" {0,3}(?:=+|-+)\s*", lines[index + 1]):
                title = line.strip()
        if title is None:
            continue
        title = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", title)
        title = re.sub(r"<[^>]+>", "", title).lower()
        # GitHub retains letters/numbers/underscores/hyphens and replaces spaces.
        slug = re.sub(r"[^\w\- ]", "", title).replace(" ", "-")
        anchor, suffix = slug, 0
        while anchor in used:
            suffix += 1
            anchor = f"{slug}-{suffix}"
        used.add(anchor)
        anchors.add(anchor)
    return anchors


class Validator:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.errors: list[str] = []
        self.texts: dict[Path, str] = {}

    def error(self, path: Path, message: str) -> None:
        try:
            location = path.relative_to(self.root).as_posix()
        except ValueError:
            location = str(path)
        self.errors.append(f"{location}: {message}")

    def read_text(self, path: Path) -> str | None:
        if path in self.texts:
            return self.texts[path]
        if path.is_symlink():
            self.error(path, "symlinks are not allowed; use a regular authored file")
            return None
        if not path.is_file():
            self.error(path, "required regular file is missing")
            return None
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeError, OSError) as exc:
            self.error(path, f"cannot read UTF-8 text ({exc})")
            return None
        if any(ord(char) < 32 and char not in "\t\r\n" for char in text):
            self.error(path, "binary/control-byte payload is not allowed")
            return None
        self.texts[path] = text
        return text

    def skill_files(self, folder: Path, platform: str) -> dict[str, str]:
        """Read authored files without following links or permitting payloads."""
        files = {}
        for current, directories, filenames in os.walk(folder, followlinks=False):
            current_path = Path(current)
            for name in list(directories):
                path = current_path / name
                relative = path.relative_to(folder)
                if relative.parts == ("scripts", "__pycache__"):
                    directories.remove(name)
                    continue
                allowed = relative.parts[0] == "references" or relative.parts == ("scripts",) or (
                    platform == "codex" and relative.parts == ("agents",)
                )
                if path.is_symlink():
                    self.error(path, "symlink directories are not allowed")
                    directories.remove(name)
                elif not allowed:
                    self.error(path, "unexpected skill directory; expected references/, scripts/ or Codex agents/")
                    directories.remove(name)
            for name in filenames:
                path = current_path / name
                relative = path.relative_to(folder).as_posix()
                allowed = relative == "SKILL.md" or (
                    relative.startswith("references/") and path.suffix == ".md"
                ) or (
                    path.parent == folder / "scripts" and path.suffix in SCRIPT_SUFFIXES
                ) or (platform == "codex" and relative == "agents/openai.yaml")
                if path.is_symlink():
                    self.error(path, "symlinks are not allowed")
                elif not allowed:
                    self.error(path, "unexpected skill payload; only SKILL.md, Markdown references, .py and .sh scripts, and Codex agents/openai.yaml are supported")
                else:
                    text = self.read_text(path)
                    if text is not None:
                        files[relative] = text
        return files

    def frontmatter(self, path: Path, text: str, name: str, platform: str, reviewer_agent: str | None) -> None:
        lines = text.splitlines()
        if not lines or lines[0] != "---" or "---" not in lines[1:]:
            self.error(path, "expected opening/closing --- frontmatter delimiters")
            return
        end = lines.index("---", 1)
        fields = {}
        for number, line in enumerate(lines[1:end], 2):
            match = re.fullmatch(r"([a-z][a-z_-]*): (.+)", line)
            if not match:
                self.error(path, f"line {number}: expected a flat key: string frontmatter field")
                continue
            key, value = match.groups()
            if key in fields:
                self.error(path, f"line {number}: duplicate frontmatter field {key!r}")
            kind = CLAUDE_FIELDS.get(key) if platform == "claude-code" else None
            if kind == BOOLEAN:
                if value not in {"true", "false"}:
                    self.error(path, f"line {number}: {key} must be an unquoted true or false")
                else:
                    fields[key] = value == "true"
                continue
            if value.startswith('"'):
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    self.error(path, f"line {number}: malformed JSON-quoted string for {key}")
                    continue
            elif value.startswith(("'", "|", ">", "[", "{", "&", "*", "!")):
                self.error(path, f"line {number}: use a plain or JSON-quoted single-line string")
                continue
            elif (re.search(r":(?:\s|$)|(?:^|\s)#", value)
                  or value.lower() in {"null", "~", "true", "false", "yes", "no", "on", "off"}
                  or re.fullmatch(r"[-+]?(?:\d[\d_.eE+-]*|\.(?:inf|nan))", value, re.IGNORECASE)):
                self.error(path, f"line {number}: quote this ambiguous YAML scalar as a JSON string")
                continue
            if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
                self.error(path, f"line {number}: {key} must be a nonempty single-line string")
                continue
            if isinstance(kind, tuple) and value not in kind:
                self.error(path, f"line {number}: {key} must be one of {', '.join(kind)}")
                continue
            if key == "compatibility" and len(value) > 500:
                self.error(path, f"line {number}: compatibility exceeds 500 characters")
            fields[key] = value
        required = {"name", "description"}
        allowed = required | (set(CLAUDE_FIELDS) if platform == "claude-code" else set())
        if not required <= fields.keys() or fields.keys() - allowed:
            self.error(path, f"frontmatter requires name and description; allowed {platform} fields: {', '.join(sorted(allowed))}")
        if platform == "claude-code":
            if reviewer_agent:
                if any(fields.get(key) != value for key, value in
                       {"context": "fork", "agent": reviewer_agent, "background": False}.items()):
                    self.error(path, f"reviewers require context: fork, agent: {reviewer_agent}, background: false")
            elif fields.keys() & {"context", "agent", "background"}:
                self.error(path, "forked reviewer fields belong only on reviewer skills")
        if fields.get("name") != name or not SKILL_NAME.fullmatch(fields.get("name", "")):
            self.error(path, f"frontmatter name must match the skill directory: {name}")
        if len(fields.get("description", "")) > 200:
            self.error(path, "description exceeds the 200-character portable limit")
        if not "\n".join(lines[end + 1:]).strip():
            self.error(path, "skill instructions are empty")

    def shared_core(self, path: Path, text: str) -> str | None:
        # Runtime frontmatter is deliberately host-specific; compare the actual
        # instructions, not Claude's fork/argument configuration with Codex's.
        lines = text.splitlines()
        if not lines or lines[0] != "---" or "---" not in lines[1:]:
            return None
        body = "\n".join(lines[lines.index("---", 1) + 1:]).strip()
        if FOOTER_HEADING.search(body):
            self.error(path, "host integration footers were removed; delete the integration section")
        return body

    def manifest(self) -> dict | None:
        """The skill inventory, so that adding a skill needs no validator edit."""
        path = self.root / MANIFEST
        text = self.read_text(path)
        if text is None:
            return None
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            self.error(path, f"invalid manifest ({exc})")
            return None
        skills = data.get("skills") if isinstance(data, dict) else None
        if not isinstance(skills, dict) or not skills:
            self.error(path, "invalid manifest: expected a skills object with at least one skill")
            return None
        for key in sorted(data.keys() - MANIFEST_KEYS):
            self.error(path, f"unknown manifest key {key!r}")
        for name, entry in skills.items():
            if not SKILL_NAME.fullmatch(name):
                self.error(path, f"invalid skill name {name!r}")
            if not isinstance(entry, dict):
                self.error(path, f"{name}: entry must be an object")
                return None
            for key in sorted(entry.keys() - ENTRY_KEYS):
                self.error(path, f"{name}: unknown entry key {key!r}")
            if not isinstance(entry.get("reviewer_agent", ""), str):
                self.error(path, f"{name}: reviewer_agent must be a string")
            if not isinstance(entry.get("four_cases", False), bool):
                self.error(path, f"{name}: four_cases must be true or false")
        for key in ("four_cases_documents", "identical_scripts"):
            values = data.setdefault(key, [])
            if not isinstance(values, list) or not all(
                    isinstance(value, str) and value and not Path(value).is_absolute()
                    and ".." not in Path(value).parts for value in values):
                self.error(path, f"{key} must be a list of repository-relative paths")
                data[key] = []
        return data

    def reviewer_agent(self, agent: str) -> None:
        path = self.root / "claude-code" / "agents" / f"{agent}.md"
        if not SKILL_NAME.fullmatch(agent):
            self.error(self.root / MANIFEST, f"unknown reviewer agent {agent!r}")
            return
        if not path.is_file():
            self.error(path, "missing reviewer agent definition")
            return
        text = self.read_text(path)
        if text is None:
            return
        lines = text.splitlines()
        if not lines or lines[0] != "---" or "---" not in lines[1:]:
            self.error(path, "agent definition requires frontmatter")
            return
        fields = dict((key.strip(), value.strip()) for key, _, value in
                      (line.partition(":") for line in lines[1:lines.index("---", 1)]))
        if fields.get("name") != agent:
            self.error(path, f"agent name must match the file: {agent}")
        if not fields.get("description"):
            self.error(path, "agent definition requires a description")
        tools, denied = ({item.strip() for item in fields.get(key, "").split(",") if item.strip()}
                         for key in ("tools", "disallowedTools"))
        # An explicit allow-list without write tools, or a deny-list naming all of them.
        if (tools & WRITE_TOOLS) or (not tools and not WRITE_TOOLS <= denied):
            self.error(path, "reviewer agents must not have Edit, Write or NotebookEdit")

    def check_four_cases(self, path: Path, text: str) -> None:
        if FOUR_CASES not in text:
            self.error(path, "missing the canonical four-case sentence (FOUR_CASES in scripts/validate.py), verbatim")

    def metadata(self, path: Path, text: str, name: str) -> None:
        lines = text.splitlines()
        if not lines or lines[0] != "interface:":
            self.error(path, "expected one interface: mapping with JSON-quoted string fields")
            return
        fields = {}
        policy = None  # https://learn.chatgpt.com/docs/build-skills (checked 2026-12-13)
        required = {"display_name", "short_description", "default_prompt"}
        for number, line in enumerate(lines[1:], 2):
            if not line.strip():
                continue
            if line == "policy:":
                if policy is not None:
                    self.error(path, f"line {number}: duplicate policy mapping")
                policy = {} if policy is None else policy
                continue
            if policy is not None:
                match = re.fullmatch(r"  (allow_implicit_invocation): (true|false)", line)
                if not match:
                    self.error(path, f"line {number}: expected allow_implicit_invocation with an unquoted true or false")
                elif match.group(1) in policy:
                    self.error(path, f"line {number}: duplicate policy field {match.group(1)!r}")
                else:
                    policy[match.group(1)] = match.group(2) == "true"
                continue
            match = re.fullmatch(r"  ([a-z_]+): (\".*\")", line)
            if not match:
                self.error(path, f"line {number}: expected two-space indentation and a JSON-quoted string")
                continue
            key, encoded = match.groups()
            if key in fields:
                self.error(path, f"line {number}: duplicate interface field {key!r}")
            try:
                value = json.loads(encoded)
            except json.JSONDecodeError:
                self.error(path, f"line {number}: invalid JSON-quoted value for {key}")
                continue
            if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
                self.error(path, f"line {number}: {key} must be a nonempty single-line string")
                continue
            fields[key] = value
        if policy == {}:
            self.error(path, "policy mapping is empty")
        if set(fields) != required:
            self.error(path, "interface must contain exactly display_name, short_description, and default_prompt")
        if "short_description" in fields and not 25 <= len(fields["short_description"]) <= 64:
            self.error(path, "short_description must be 25–64 characters")
        if "default_prompt" in fields and not re.search(r"\$" + re.escape(name) + r"(?![\w-])", fields["default_prompt"]):
            self.error(path, f"default_prompt must explicitly invoke ${name}")

    def check_skills(self) -> None:
        manifest = self.manifest()
        if manifest is None:
            return
        skills = manifest["skills"]
        expected = frozenset(skills)
        packages = {}
        cores = {}
        for relative in manifest["four_cases_documents"]:
            text = self.read_text(self.root / relative)
            if text is not None:
                self.check_four_cases(self.root / relative, text)
        agents = {entry.get("reviewer_agent") for entry in skills.values()}
        for agent in sorted(filter(None, agents - BUILTIN_AGENTS)):
            self.reviewer_agent(agent)
        for platform in PLATFORMS:
            if (self.root / platform).is_symlink():
                self.error(self.root / platform, "platform directory must not be a symlink")
                continue
            root = self.root / platform / "skills"
            if root.is_symlink() or not root.is_dir():
                self.error(root, f"expected a regular directory containing the {len(expected)} skills")
                continue
            entries = {path.name: path for path in root.iterdir()}
            for name in sorted(expected - entries.keys()):
                self.error(root / name, "missing expected skill directory")
            for name in sorted(entries.keys() - expected):
                self.error(entries[name], f"unexpected entry; this package must contain exactly the {len(expected)} YB skills")
            for name in sorted(expected & entries.keys()):
                folder = entries[name]
                if folder.is_symlink() or not folder.is_dir():
                    self.error(folder, "skill must be a regular directory, not a symlink or file")
                    continue
                files = self.skill_files(folder, platform)
                packages[platform, name] = files
                if "SKILL.md" not in files:
                    self.error(folder / "SKILL.md", "missing readable skill entrypoint")
                else:
                    self.frontmatter(folder / "SKILL.md", files["SKILL.md"], name, platform,
                                     skills[name].get("reviewer_agent"))
                    cores[platform, name] = self.shared_core(folder / "SKILL.md", files["SKILL.md"])
                    if skills[name].get("four_cases"):
                        self.check_four_cases(folder / "SKILL.md", files["SKILL.md"])
                if platform == "codex":
                    if "agents/openai.yaml" not in files:
                        self.error(folder / "agents/openai.yaml", "missing readable Codex display metadata")
                    else:
                        self.metadata(folder / "agents/openai.yaml", files["agents/openai.yaml"], name)
        # Codex is the reference edition; every other platform must carry the same instructions.
        for platform in PLATFORMS:
            if platform == "codex":
                continue
            for name in sorted(expected):
                left, right = ("codex", name), (platform, name)
                if left not in packages or right not in packages:
                    continue
                skill = self.root / platform / "skills" / name
                if cores.get(left) is not None and cores.get(right) is not None and cores[left] != cores[right]:
                    self.error(skill / "SKILL.md", "shared core differs from Codex; synchronize the instructions")
                # Description is discovery guidance and must also agree, even though
                # other frontmatter differs between hosts.
                def description(files):
                    return next((line for line in files.get("SKILL.md", "").splitlines()
                                 if line.startswith("description: ")), None)
                if description(packages[left]) != description(packages[right]):
                    self.error(skill / "SKILL.md", "description differs from Codex")
                for prefix, kind in (("references/", "reference"), ("scripts/", "script")):
                    a = {k: v for k, v in packages[left].items() if k.startswith(prefix)}
                    b = {k: v for k, v in packages[right].items() if k.startswith(prefix)}
                    for relative in sorted(a.keys() | b.keys()):
                        if a.get(relative) != b.get(relative):
                            self.error(skill / relative, f"{kind} differs or is missing between platforms")
        # A script shipped by several skills stays one program (each skill installs alone).
        for relative in manifest["identical_scripts"]:
            copies = {name: packages["codex", name][relative] for name in sorted(expected)
                      if relative in packages.get(("codex", name), {})}
            if len(set(copies.values())) > 1:
                self.error(self.root / "codex/skills",
                           f"copies of {relative} must be identical ({', '.join(copies)})")

    def check_link(self, source: Path, target: str, line: int) -> None:
        target = target.removeprefix("<").removesuffix(">")
        target = re.sub(r"\\([ ()\[\]])", r"\1", target)
        try:
            url = urlsplit(target)
        except ValueError:
            self.error(source, f"line {line}: malformed link {target!r}")
            return
        if url.scheme and url.scheme.lower() != "file":
            return
        if url.netloc and not url.scheme:  # Protocol-relative external URL.
            return
        local = unquote(url.path)
        if url.scheme == "file" or local.startswith(("/", "\\")):
            self.error(source, f"line {line}: local link must use a repository-relative path: {target!r}")
            return
        path = source.parent / local if local else source
        try:
            resolved = path.resolve()
            exists = resolved.exists()
        except (OSError, RuntimeError, ValueError) as exc:
            self.error(source, f"line {line}: invalid local link {target!r} ({exc})")
            return
        if not resolved.is_relative_to(self.root):
            self.error(source, f"line {line}: local link escapes the repository: {target!r}")
            return
        if not exists:
            self.error(source, f"line {line}: missing local link target {target!r}")
            return
        if url.fragment and resolved.suffix.lower() == ".md":
            text = self.read_text(resolved)
            if text is not None and unquote(url.fragment) not in markdown_anchors(text):
                self.error(source, f"line {line}: unknown heading anchor in {target!r}")

    def check_markdown(self) -> None:
        for current, directories, filenames in os.walk(self.root, followlinks=False):
            directories[:] = sorted(name for name in directories if name not in SKIP_DIRECTORIES and not (Path(current) / name).is_symlink())
            for name in sorted(filenames):
                path = Path(current) / name
                if path.suffix.lower() != ".md":
                    continue
                text = self.read_text(path)
                if text is None:
                    continue
                text = without_fences(text)
                # Ignore code spans, retaining line numbers.
                text = re.sub(r"(`+)(.*?)\1", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.DOTALL)
                definitions = {}
                for match in REFERENCE_DEFINITION.finditer(text):
                    key = " ".join(match.group(1).lower().split())
                    definitions[key] = match.group(2)
                    self.check_link(path, match.group(2), text.count("\n", 0, match.start()) + 1)
                for match in INLINE_LINK.finditer(text):
                    self.check_link(path, match.group("target"), text.count("\n", 0, match.start()) + 1)
                for match in REFERENCE_USE.finditer(text):
                    key = " ".join((match.group(2) or match.group(1)).lower().split())
                    if key not in definitions:
                        self.error(path, f"line {text.count(chr(10), 0, match.start()) + 1}: undefined link reference {key!r}")

    def run(self) -> list[str]:
        if not self.root.is_dir():
            self.error(self.root, "repository directory does not exist")
            return self.errors
        self.check_skills()
        self.check_markdown()
        return self.errors


def validate(root: Path) -> list[str]:
    return Validator(root).run()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="repository root (default: the parent of scripts/)")
    args = parser.parse_args(argv)
    errors = validate(args.root)
    if errors:
        print(f"Validation failed with {len(errors)} error(s):", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    count = len(json.loads((args.root / MANIFEST).read_text(encoding="utf-8"))["skills"])
    print(f"Validated {count} skills for each platform: names, metadata, shared content, references, scripts, payloads, and local Markdown links.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
