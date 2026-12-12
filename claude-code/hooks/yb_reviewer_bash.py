#!/usr/bin/env python3
"""PreToolUse guard for the yb reviewer agents: no shell writes outside temporary folders.

This is a finite command parser, not a sandbox. Interpreters, build tools and scripts
that write files are not detected.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True  # Importing the sibling must not litter the hook folder.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from yb_merge_gate import strip_quoted_heredocs, strip_shell_comments  # noqa: E402

AGENTS = {"yb-reviewer", "yb-ui-reviewer"}
# Longest first, so that ">>" is not read as two ">".
OPERATORS = ("&>>", "<<<", "<<-", "&&", "||", ";;", "|&", ">>", ">|", ">&", "&>", "<>", "<<", "<&",
             ";", "&", "|", "(", ")", "<", ">", "\n")
WRITE_REDIRECTS = {">", ">>", ">|", ">&", "&>", "&>>", "<>"}
READ_REDIRECTS = {"<", "<<", "<<-", "<<<", "<&"}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "done", "fi", "esac", "!", "{", "}", "coproc"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
# Wrapper name -> options that consume the next word.
WRAPPERS = {
    "builtin": (), "command": (), "exec": ("-a",), "nohup": (), "time": (), "setsid": (),
    "stdbuf": ("-i", "-o", "-e"), "nice": ("-n",), "env": ("-u", "-C", "--unset", "--chdir"),
    "sudo": ("-u", "-g", "-h", "-p", "-C", "-T", "-r", "-t"), "timeout": ("-s", "-k", "--signal", "--kill-after"),
    "xargs": ("-I", "-n", "-P", "-L", "-s", "-E", "-d", "-a"),
}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
GIT_READ = {
    "annotate", "blame", "cat-file", "check-attr", "check-ignore", "cherry", "count-objects", "describe",
    "diff", "diff-files", "diff-index", "diff-tree", "fetch", "for-each-ref", "grep", "help", "log",
    "ls-files", "ls-remote", "ls-tree", "merge-base", "name-rev", "range-diff", "rev-list", "rev-parse",
    "shortlog", "show", "show-ref", "status", "var", "version", "whatchanged",
}
GIT_SUBCOMMANDS = {  # Reading forms of commands that can also write.
    "notes": {"", "list", "show"}, "reflog": {"", "show"}, "remote": {"", "show", "get-url"},
    "stash": {"list", "show"}, "submodule": {"", "status"}, "worktree": {"list"},
}


class Block(Exception):
    pass


def closing(command, index):
    """Index of the parenthesis that closes the one just before index."""
    depth, quote = 1, None
    while index < len(command):
        char = command[index]
        if char == "\\" and quote != "'":
            index += 2
            continue
        if quote:
            quote = None if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char in "()":
            depth += 1 if char == "(" else -1
            if not depth:
                return index
        index += 1
    raise Block("cannot read an unterminated substitution")


def lex(command):
    """Return (tokens, substitutions). A token is (is_operator, text)."""
    tokens, substitutions = [], []
    word, quote, quoted, index = None, None, False, 0

    def flush():
        nonlocal word, quoted
        if word is not None:
            tokens.append((False, word))
        word, quoted = None, False

    while index < len(command):
        char = command[index]
        if quote == "'":
            if char == "'":
                quote = None
            else:
                word += char
            index += 1
            continue
        if char == "\\":
            following = command[index + 1:index + 2]
            if following != "\n":
                word, quoted = (word or "") + following, True
            index += 2
            continue
        if char == "`":
            end = index + 1
            while end < len(command) and command[end] != "`":
                end += 2 if command[end] == "\\" else 1
            if end >= len(command):
                raise Block("cannot read an unterminated substitution")
            substitutions.append(command[index + 1:end])
            word, index = (word or "") + "$?", end + 1
            continue
        if command.startswith("$((", index):
            end = closing(command, index + 2)
            substitutions.extend(lex(command[index + 3:end - 1])[1])
            word, index = (word or "") + "$?", end + 1
            continue
        if command.startswith("$(", index) or (quote is None and command[index:index + 2] in ("<(", ">(")):
            end = closing(command, index + 2)
            substitutions.append(command[index + 2:end])
            word, index = (word or "") + "$?", end + 1
            continue
        if quote == '"':
            if char == '"':
                quote = None
            else:
                word += char
            index += 1
            continue
        if char in "'\"":
            quote, quoted, word, index = char, True, word or "", index + 1
            continue
        if char in " \t\r":
            flush()
            index += 1
            continue
        operator = next((item for item in OPERATORS if command.startswith(item, index)), None)
        if operator:
            if operator[0] in "<>" and word and word.isdigit() and not quoted:
                word = None  # A file-descriptor number belongs to the redirection.
            flush()
            tokens.append((True, operator))
            index += len(operator)
            continue
        word, index = (word or "") + char, index + 1
    if quote:
        raise Block("cannot read an unterminated quote")
    flush()
    return tokens, substitutions


def within(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


class Guard:
    def __init__(self, cwd, environment):
        self.cwd = os.path.realpath(cwd)
        self.tmpdir = environment.get("TMPDIR", "")
        roots = (self.tmpdir, tempfile.gettempdir(), "/tmp")
        self.scratch_roots = {os.path.realpath(root) for root in roots if root}
        result = subprocess.run(["git", "-C", self.cwd, "rev-parse", "--show-toplevel"],
                                capture_output=True, text=True, env=environment, timeout=10)
        project = environment.get("CLAUDE_PROJECT_DIR")
        self.protected = {os.path.realpath(result.stdout.strip() if result.returncode == 0 else self.cwd)}
        if project:
            self.protected.add(os.path.realpath(project))

    def scratch(self, target, *, root_itself=True):
        if self.tmpdir:
            target = re.sub(r"\$(?:\{TMPDIR\}|TMPDIR(?![A-Za-z0-9_]))", lambda _: self.tmpdir, target)
        if "$" in target or target.startswith("~"):
            return False
        path = os.path.realpath(os.path.join(self.cwd, target))
        if any(within(path, root) or within(root, path) for root in self.protected):
            return False
        return any(within(path, root) and (root_itself or path != root) for root in self.scratch_roots)

    def require(self, action, targets):
        if not targets:
            raise Block(f"{action} is blocked: no explicit temporary target")
        for target in targets:
            # Removing a whole temporary folder would take other work with it.
            removal = action in {"rm", "rmdir", "mv", "shred", "unlink"}
            if target not in {"/dev/null", "/dev/stdout", "/dev/stderr"} and not self.scratch(
                    target, root_itself=not removal):
                raise Block(f"{action} on {target!r} is blocked")

    def command(self, command, depth=0):
        if depth > 8:
            raise Block("command nesting is too deep to check")
        tokens, substitutions = lex(strip_shell_comments(strip_quoted_heredocs(command)))
        for inner in substitutions:
            self.command(inner, depth + 1)
        words, redirect = [], None
        for operator, text in [*tokens, (True, ";")]:
            if redirect:
                if operator:
                    if text in "()":  # Unreadable targets such as zsh globs.
                        raise Block("redirection to an unreadable target is blocked")
                elif redirect in WRITE_REDIRECTS and not (redirect == ">&" and re.fullmatch(r"\d+|-", text)):
                    self.require("redirection", [text])
                redirect = None
            elif operator and text in WRITE_REDIRECTS | READ_REDIRECTS:
                redirect = text
            elif operator:
                self.program(words, depth)
                words = []
            else:
                words.append(text)

    def program(self, words, depth):
        words = list(words)
        while words:
            if words[0] in KEYWORDS or ASSIGNMENT.match(words[0]):
                words.pop(0)
                continue
            name = os.path.basename(words[0])
            if name not in WRAPPERS:
                break
            words.pop(0)
            if name == "command" and words[:1] and words[0] in {"-v", "-V"}:
                return
            replaces = False
            while words and words[0].startswith("-"):
                option = words.pop(0)
                if option == "--":
                    break
                if name == "env" and (option.startswith("-S") or option.startswith("--split-string")):
                    value = option[2:] if option.startswith("-S") else option.partition("=")[2]
                    self.command(" ".join(([value] if value else []) + words), depth + 1)
                    return
                replaces = replaces or option.startswith("-I")
                if option in WRAPPERS[name] and words:
                    words.pop(0)
            if name == "timeout" and words:
                words.pop(0)  # The duration.
            if name == "xargs" and words and not replaces:
                words.append("{}")  # Operands from standard input are unknown.
        if not words:
            return
        name, args = os.path.basename(words[0]), words[1:]
        flags = [arg for arg in args if arg.startswith("-") and arg != "-"]
        operands = [arg for arg in args if arg and not arg.startswith("-")]
        if name == "eval":
            self.command(" ".join(args), depth + 1)
        elif name in SHELLS:
            for position, arg in enumerate(args):
                if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", arg):
                    script = [value for value in args[position + 1:] if not value.startswith("-")]
                    self.command(script[0] if script else "", depth + 1)
                    return
            if "-s" in flags or (not operands and not {"--version", "--help"} & set(flags)):
                raise Block(f"{name} reading commands from input is blocked")
        elif name in {"rm", "rmdir", "unlink", "shred", "mv"}:
            targets = operands + [arg.partition("=")[2] for arg in flags if arg.startswith("--target-directory=")]
            self.require(name, targets)
        elif name in {"touch", "mkdir", "truncate"}:
            values = {"touch": ("-r", "-d", "-t"), "mkdir": ("-m",), "truncate": ("-s", "-r")}[name]
            self.require(name, [arg for position, arg in enumerate(args) if not arg.startswith("-")
                                and (not position or args[position - 1] not in values)])
        elif name in {"chmod", "chown", "chgrp"}:
            self.require(name, operands[1:])
        elif name in {"cp", "ln", "install", "rsync"}:
            explicit = [arg.partition("=")[2] for arg in flags if arg.startswith("--target-directory=")]
            explicit += [args[position + 1] for position, arg in enumerate(args[:-1]) if arg == "-t" and name != "rsync"]
            if name == "rsync" and "--remove-source-files" in flags:
                explicit = operands
            self.require(name, explicit or operands[-1:])
        elif name == "tee":
            if operands:
                self.require(name, operands)
        elif name == "dd":
            targets = [arg[3:] for arg in args if arg.startswith("of=")]
            if targets:
                self.require(name, targets)
        elif name in {"sed", "perl"}:
            cluster = r"-[nErsuz]*i" if name == "sed" else r"-[acnplswWtT0]*i"
            in_place = any(flag.startswith("--in-place") or re.match(cluster, flag) for flag in flags)
            if in_place:
                values = {args[position + 1] for position, arg in enumerate(args[:-1])
                          if re.fullmatch(r"-[A-Za-z]*[eEf]|--(?:expression|file)", arg)}
                files = [arg for arg in operands if arg not in values]
                self.require(f"{name} in-place editing", files if values else files[1:])
        elif name == "patch":
            if "--dry-run" not in flags:
                self.require(name, [args[position + 1] for position, arg in enumerate(args[:-1]) if arg == "-d"])
        elif name == "find":
            self.find(args, depth)
        elif name == "git":
            self.git(args)
        elif name == "gh" and "pr" in operands:
            action = operands[operands.index("pr") + 1:][:1]
            if action and action[0] in {"checkout", "merge"}:
                raise Block(f"gh pr {action[0]} is blocked")

    def find(self, args, depth):
        roots = []
        for arg in args:
            if arg in {"-H", "-L", "-P"}:
                continue
            if arg.startswith("-") or arg in {"(", "!"}:
                break
            roots.append(arg)
        roots = roots or ["."]
        temporary = all(self.scratch(root) for root in roots)
        index = 0
        while index < len(args):
            arg = args[index]
            if arg == "-delete":
                self.require("find -delete", roots)
            elif arg in {"-fprint", "-fprint0", "-fprintf", "-fls"} and args[index + 1:]:
                self.require(f"find {arg}", args[index + 1:index + 2])
            elif arg in {"-exec", "-execdir", "-ok", "-okdir"}:
                end = next((position for position in range(index + 1, len(args)) if args[position] in {";", "+"}),
                           len(args))
                inner = [roots[0] if temporary and word == "{}" else word for word in args[index + 1:end]]
                self.program(inner, depth + 1)
                index = end
            index += 1

    def git(self, args):
        args, directory, redirected = list(args), None, False
        while args and args[0].startswith("-"):
            option = args.pop(0)
            if option == "-C" and args:
                directory = args.pop(0)
            elif option == "-c" and args:
                if args.pop(0).lower().startswith("alias."):
                    raise Block("git aliases on the command line are blocked")
            elif option.startswith(("--git-dir", "--work-tree")):
                redirected = True
                if "=" not in option and args:
                    args.pop(0)
        if not args:
            return
        subcommand, rest = args[0], args[1:]
        for position, arg in enumerate(rest):
            if arg == "--output" or arg.startswith("--output="):
                self.require("git --output", [arg.partition("=")[2]] if "=" in arg else rest[position + 1:position + 2])
        if subcommand != "push" and directory is not None and not redirected and self.scratch(directory):
            return
        flags = {arg.partition("=")[0] for arg in rest if arg.startswith("-")}
        operands = [arg for arg in rest if not arg.startswith("-")]
        if subcommand in GIT_READ:
            return
        if subcommand in GIT_SUBCOMMANDS:
            if (operands[:1] or [""])[0] in GIT_SUBCOMMANDS[subcommand] and not (subcommand == "stash" and not operands):
                return
        elif subcommand == "branch":
            listing = {"--list", "-l", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at",
                       "--sort", "--format"}
            writing = {"-d", "-D", "-m", "-M", "-c", "-C", "-f", "-u", "--delete", "--move", "--copy", "--force",
                       "--set-upstream-to", "--unset-upstream", "--edit-description"}
            if not flags & writing and (not operands or flags & listing):
                return
        elif subcommand == "tag":
            listing = {"--list", "-l", "-n", "-v", "--verify", "--contains", "--no-contains", "--merged",
                       "--no-merged", "--points-at", "--sort", "--format"}
            writing = {"-a", "-d", "-e", "-f", "-F", "-m", "-s", "-u", "--annotate", "--delete", "--edit",
                       "--file", "--force", "--local-user", "--message", "--sign"}
            if not flags & writing and (not operands or flags & listing):
                return
        elif subcommand == "config":
            writing = {"--add", "--edit", "-e", "--remove-section", "--rename-section", "--replace-all",
                       "--unset", "--unset-all"}
            reading = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "-l"}
            if not flags & writing and (flags & reading or operands[:1] in (["get"], ["list"]) or len(operands) == 1):
                return
        elif subcommand in {"clone", "init"}:
            values = {"-b", "--branch", "--depth", "-o", "--origin", "--reference", "-c", "--config", "--filter",
                      "-j", "--jobs", "--shallow-since", "--template"}
            paths = [arg for position, arg in enumerate(rest)
                     if not arg.startswith("-") and (not position or rest[position - 1] not in values)]
            target = paths[1:2] if subcommand == "clone" else paths[:1]
            self.require(f"git {subcommand}", target)
            return
        raise Block(f"git {subcommand} is blocked")


def main():
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise Block("invalid hook input")
        if payload.get("agent_type") not in AGENTS:
            return 0
        command = payload.get("tool_input", {}).get("command")
        cwd = payload.get("cwd")
        if not isinstance(command, str) or not isinstance(cwd, str):
            raise Block("invalid hook input")
        Guard(cwd, os.environ.copy()).command(command)
    except (Block, ValueError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as exc:
        print(f"yb-reviewer-guard: {exc}. Reviewers write only under $TMPDIR or /tmp, with the path written out; "
              "otherwise report what you could not check.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
