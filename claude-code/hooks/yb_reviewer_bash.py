#!/usr/bin/env python3
"""PreToolUse guard for the yb reviewer agents: no shell writes outside temporary folders.

This is a finite command parser, not a sandbox. Interpreters, build tools and scripts
that write files are not detected.
"""
from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

AGENTS = {"yb-reviewer", "yb-ui-reviewer"}
# Longest first, so that ">>" is not read as two ">".
OPERATORS = ("&>>", "<<<", "<<-", "&&", "||", ";;", "|&", ">>", ">|", ">&", "&>", "<>", "<<", "<&",
             ";", "&", "|", "(", ")", "<", ">", "\n")
WRITE_REDIRECTS = {">", ">>", ">|", ">&", "&>", "&>>", "<>"}
READ_REDIRECTS = {"<", "<<", "<<-", "<<<", "<&"}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "done", "fi", "esac", "!", "{", "}", "coproc"}
RESERVED = {"[[", "]]", "{", "if", "then", "elif", "else", "while", "until", "do"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
# Wrapper name -> options that consume the next word.
WRAPPERS = {
    "builtin": (), "command": (), "nohup": (), "setsid": (),
    "env": ("-u", "-C", "-P", "--unset", "--chdir"),
    "exec": ("-a",),
    "nice": ("-n", "--adjustment"),
    "stdbuf": ("-i", "-o", "-e", "--input", "--output", "--error"),
    "sudo": ("-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-r", "-t", "-U", "--user", "--group",
             "--host", "--prompt", "--chdir", "--chroot", "--role", "--type", "--other-user"),
    "time": ("-f", "-o", "--format", "--output"),
    "timeout": ("-s", "-k", "--signal", "--kill-after"),
    "xargs": ("-a", "-d", "-E", "-I", "-J", "-L", "-n", "-P", "-R", "-s", "-S", "--arg-file", "--delimiter",
              "--max-args", "--max-procs", "--max-chars", "--process-slot-var"),
}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
STDIN_PATHS = (["/dev/stdin"], ["/dev/fd/0"])
HEREDOC = re.compile(r"""<<(-?)[ \t]*((?:\\.|'[^']*'|"[^"]*"|[^\s;&|<>()'"\\`])+)""")
# Any way of giving TMPDIR a new value, after which "$TMPDIR" is no longer the folder this hook knows.
REASSIGNS_TMPDIR = re.compile(
    r"(?<![$\w{])TMPDIR(?:\[[^]]*\])?\+?=|\$\{TMPDIR:?=|"
    r"\b(?:unset|read|for|export|declare|typeset|local|readonly|mapfile|readarray|getopts|printf[ \t]+-v)\b"
    r"[^;&|\n]*?(?<![$\w{])TMPDIR\b")
REMOTE_URL = re.compile(r"[\w+.-]+://|[\w.-]+@[\w.-]+:")
GIT_READ = {
    "annotate", "blame", "cat-file", "check-attr", "check-ignore", "cherry", "count-objects", "describe",
    "diff", "diff-files", "diff-index", "diff-tree", "for-each-ref", "grep", "help", "log",
    "ls-files", "ls-remote", "ls-tree", "merge-base", "name-rev", "range-diff", "rev-list", "rev-parse",
    "shortlog", "show", "show-branch", "show-ref", "status", "var", "version", "whatchanged",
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


def ansi_end(command, index):
    """Index of the quote that closes the $'...' starting at index; a backslash escapes inside it."""
    index += 2
    while index < len(command):
        if command[index] == "'":
            return index
        index += 2 if command[index] == "\\" else 1
    raise Block("cannot read an unterminated quote")


def arithmetic(command, index):
    """End of the (( )) that starts at index, or None when it is two nested subshells."""
    end = closing(command, index + 1)
    return end if closing(command, index + 2) == end - 1 else None


def takes_next(option, value_flags):
    """Whether this option's value is the following word; short options may be clustered."""
    if option.startswith("--"):
        return option in value_flags
    for position, letter in enumerate(option[1:], 1):
        if "-" + letter in value_flags:
            return position == len(option) - 1
    return False


def body_substitutions(body):
    """Commands run while the shell expands an unquoted heredoc. Quotes are literal there."""
    found, index = [], 0
    while index < len(body):
        if body[index] == "\\":
            index += 2
            continue
        if body[index] == "`":
            end = body.find("`", index + 1)
            if end < 0:
                raise Block("cannot read an unterminated substitution")
            found.append(body[index + 1:end])
            index = end + 1
            continue
        if body.startswith("$((", index) and arithmetic(body, index + 1):
            end = arithmetic(body, index + 1)
            found.extend(body_substitutions(body[index + 3:end - 1]))
            index = end + 1
            continue
        if body.startswith("$(", index):
            end = closing(body, index + 2)
            found.append(body[index + 2:end])
            index = end + 1
            continue
        index += 1
    return found


def preprocess(command):
    """Drop comments and heredoc bodies; return the rest and the commands those bodies run."""
    output, found, pending, stack = [], [], [], [""]
    index, word_start = 0, True
    while index < len(command):
        char, inside = command[index], stack[-1]
        if inside == "'":
            if char == "'":
                stack.pop()
        elif char == "\\":
            output.append(command[index:index + 2])
            if command[index + 1:index + 2] != "\n":
                word_start = False
            index += 2
            continue
        elif (command.startswith("$((", index) and arithmetic(command, index + 1)) or (
                inside != '"' and word_start and command.startswith("((", index) and arithmetic(command, index)):
            end = arithmetic(command, index + (char == "$"))
            output.append(command[index:end + 1])  # "<<" inside is a shift, not a heredoc.
            index, word_start = end + 1, False
            continue
        elif inside != '"' and command.startswith("$'", index):
            end = ansi_end(command, index)
            output.append(command[index:end + 1])
            index, word_start = end + 1, False
            continue
        elif char == "`":
            if inside == "`":
                stack.pop()
            else:
                stack.append("`")
            word_start = True
        elif command.startswith("$(", index):
            output.append("$(")
            stack.append("(")
            index, word_start = index + 2, True
            continue
        elif inside == '"':
            if char == '"':
                stack.pop()
        elif char in "'\"":
            stack.append(char)
            word_start = False
        elif char == "#" and word_start:
            end = command.find("\n", index)
            index = len(command) if end < 0 else end
            continue
        elif command.startswith("<<<", index):
            output.append("<<<")
            index, word_start = index + 3, True
            continue
        elif command.startswith("<<", index) and HEREDOC.match(command, index):
            match = HEREDOC.match(command, index)
            delimiter = re.sub(r"""\\(.)|['"]""", lambda part: part[1] or "", match[2])
            pending.append((delimiter, bool(match[1]), bool(re.search(r"""['"\\]""", match[2]))))
            output.append("</dev/null")  # The body goes, so the marker goes: a later pass must not look for it.
            index, word_start = match.end(), False
            continue
        elif char == "\n" and pending:
            output.append(char)
            index += 1
            for delimiter, strip_tabs, quoted in pending:
                body = []
                while True:
                    if index >= len(command):
                        raise Block("cannot read an unterminated heredoc")
                    end = command.find("\n", index)
                    end = len(command) if end < 0 else end
                    line, index = command[index:end], end + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                        break
                    body.append(line)
                if not quoted:
                    found.extend(body_substitutions("\n".join(body)))
            pending, word_start = [], True
            continue
        else:
            if char == "(":
                stack.append("(")
            elif char == ")" and inside == "(":
                stack.pop()
            word_start = char.isspace() or char in ";&|()<>"
        output.append(char)
        index += 1
    return "".join(output), found


def lex(command):
    """Return (tokens, substitutions). A token is (is_operator, text)."""
    tokens, substitutions = [], []
    word, quote, quoted, index = None, None, False, 0

    def flush():
        nonlocal word, quoted
        if word is not None:
            if quoted and word in RESERVED:
                word = "'" + word  # Quoted, these are ordinary words: a command name, not syntax.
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
        if quote is None and command.startswith("$'", index):
            end = ansi_end(command, index)
            text = command[index + 2:end].encode("latin-1", "backslashreplace").decode("unicode_escape")
            word, quoted, index = (word or "") + text, True, end + 1
            continue
        if command.startswith("$((", index) and arithmetic(command, index + 1):
            end = arithmetic(command, index + 1)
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
        if word is None and command.startswith("((", index) and arithmetic(command, index):
            end = arithmetic(command, index)
            substitutions.extend(lex(command[index + 2:end - 1])[1])
            word, index = "$?", end + 1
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


def braces(word):
    """Expand {a,b} as the shell would; a {1..9} range becomes a wildcard."""
    word = re.sub(r"\{-?\w+\.\.-?\w+(?:\.\.-?\d+)?\}", "*", word)
    words = [word]
    for _ in range(64):
        match = next((found for found in (re.search(r"\{([^{}]*,[^{}]*)\}", item) for item in words) if found), None)
        if not match:
            return words
        item = words.pop(words.index(match.string))
        words += [item[:match.start()] + part + item[match.end():] for part in match[1].split(",")]
    raise Block("brace expansion is too large to check")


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
        return all(self.expanded(word, root_itself) for word in braces(target))

    def expanded(self, target, root_itself):
        wildcard = re.search(r"[*?\[]", target)
        if not wildcard:
            return self.contained(target, root_itself)
        # A wildcard can reach anything under the folder written before it, so that folder must pass.
        cut = target.rfind("/", 0, wildcard.start()) + 1
        for part in target[cut:].split("/"):
            if part == ".." or (part.startswith(".") and fnmatch.fnmatchcase("..", part)):
                return False
        matches = glob.glob(os.path.join(glob.escape(self.cwd), target))  # Links among them count too.
        return all(self.contained(path, root_itself) for path in [target[:cut] or ".", *matches])

    def contained(self, target, root_itself):
        path = os.path.realpath(os.path.join(self.cwd, target))
        if any(within(path, root) or within(root, path) for root in self.protected):
            return False
        # Removing a temporary folder, or one above it, empties it even when it sits inside another one.
        if not root_itself and any(within(root, path) for root in self.scratch_roots):
            return False
        return any(within(path, root) for root in self.scratch_roots)

    def require(self, action, targets):
        if not targets:
            raise Block(f"{action} is blocked: no explicit temporary target")
        for target in targets:
            # Removing a whole temporary folder would take other work with it.
            removal = action in {"rm", "rmdir", "mv", "shred", "unlink", "find -delete"}
            if target not in {"/dev/null", "/dev/stdout", "/dev/stderr"} and not self.scratch(
                    target, root_itself=not removal):
                raise Block(f"{action} on {target!r} is blocked")

    def command(self, command, depth=0):
        if depth > 8:
            raise Block("command nesting is too deep to check")
        if not depth and REASSIGNS_TMPDIR.search(command):
            self.tmpdir = ""
        command, from_heredocs = preprocess(command)
        tokens, substitutions = lex(command)
        for inner in substitutions + from_heredocs:
            self.command(inner, depth + 1)
        words, redirect, testing = [], None, False
        for operator, text in [*tokens, (True, ";")]:
            if testing:  # Inside [[ ]], "<" and ">" compare strings.
                testing = operator or text != "]]"
            elif not redirect and not operator and text == "[[" and all(word in KEYWORDS for word in words):
                testing = True
            elif redirect:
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
        if testing:
            raise Block("cannot read an unterminated [[ test")

    def program(self, words, depth):
        words = list(words)
        while words:
            if words[0] == "function" or (words[0] == "coproc" and words[2:3] == ["{"]):
                del words[:2]  # The name; the body follows.
                continue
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
                split = name == "env" and re.fullmatch(r"(?:-[iv0]*S|--split-string(?:=|$))(.*)", option, re.DOTALL)
                if split:
                    self.command(" ".join(([split[1]] if split[1] else []) + words), depth + 1)
                    return
                replaces = replaces or option.startswith(("-I", "-J"))
                if takes_next(option, WRAPPERS[name]) and words:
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
            from_input = "-s" in flags or operands[:1] in STDIN_PATHS
            if from_input or (not operands and not {"--version", "--help"} & set(flags)):
                raise Block(f"{name} reading commands from input is blocked")
        elif name in {"source", "."} and operands[:1] in STDIN_PATHS:
            raise Block(f"{name} reading commands from input is blocked")
        elif name == "tar":
            self.tar(args)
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
            cluster = r"-[nErsuz]*[iI]" if name == "sed" else r"-[acnplswWtT0]*i"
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
        elif name == "gh":
            self.gh(args)

    def gh(self, args):
        words = [arg for position, arg in enumerate(args)
                 if not arg.startswith("-") and (not position or args[position - 1] not in {"-R", "--repo"})]
        if words[:1] == ["co"]:  # gh's built-in alias for "pr checkout".
            raise Block("gh co is blocked")
        action = words[words.index("pr") + 1:][:1] if "pr" in words else []
        if action and action[0] in {"checkout", "merge"}:
            raise Block(f"gh pr {action[0]} is blocked")

    def tar(self, args):
        """Extraction must name a temporary folder."""
        modes = [arg for arg in args if re.fullmatch(r"-[A-Za-z]*x[A-Za-z]*|--extract|--get", arg)]
        if args and re.fullmatch(r"[A-Za-z]*x[A-Za-z]*", args[0]):
            modes.append(args[0])
        if not modes or {"-O", "--to-stdout"} & set(args):
            return
        targets = [args[position + 1] for position, arg in enumerate(args[:-1])
                   if re.fullmatch(r"-[A-Za-z]*C|--directory", arg)]
        targets += [arg.partition("=")[2] for arg in args if arg.startswith("--directory=")]
        targets += [arg[2:] for arg in args if arg.startswith("-C") and len(arg) > 2]
        self.require("tar extraction", targets)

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
        if subcommand == "fetch":  # A forced or "source:destination" fetch moves local branches.
            forced = any(arg == "--force" or re.fullmatch(r"-[A-Za-z0-9]*f[A-Za-z0-9]*", arg) for arg in rest)
            if not forced and not any(arg.startswith("+") or (":" in arg and not REMOTE_URL.match(arg))
                                      for arg in operands):
                return
        elif subcommand == "apply":
            if flags & {"--check", "--stat", "--numstat", "--summary"} and not flags & {
                    "--apply", "--build-fake-ancestor"}:
                return
        elif subcommand == "archive" and "--exec" not in flags:
            for position, arg in enumerate(rest):
                if arg.startswith("-o"):
                    self.require("git archive -o", [arg[2:]] if arg[2:] else rest[position + 1:position + 2])
            return
        elif subcommand == "symbolic-ref":
            if not flags & {"-d", "--delete", "-m"} and len(operands) == 1:
                return
        elif subcommand in GIT_SUBCOMMANDS:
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
