#!/usr/bin/env python3
"""Claude PreToolUse guard for supported direct gh pr merge commands (read-only)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from urllib.parse import urlsplit

TIMEOUT = 15
SHA = re.compile(r"[0-9a-fA-F]{40}")
REPOSITORY = re.compile(r"(?:(?P<host>[a-zA-Z0-9.-]+)/)?(?P<owner>[A-Za-z0-9_.-]+)/(?P<name>[A-Za-z0-9_.-]+)")
TEAM = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_-]+")
# REST endpoints and GraphQL mutations that put code on a branch without `gh pr merge`.
API_MERGE_PATH = re.compile(r"(?:^|/)(?:pulls/[^/]+/merge|repos/(?:[^/]+/){1,2}merges)(?![\w-])")
MERGE_MUTATION = re.compile(r"mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch")
API_MERGE_MESSAGE = "direct API merges are not guarded; use gh pr merge"
# A redirection, possibly glued to a preceding control operator, at the end of an operator token.
REDIRECTION = re.compile(r"(?:&>>|&>|<<<|<<-|<<|<>|>\||>>|>&|<&|<|>)$")
# Words that can precede a command in loops, conditionals and groups.
SHELL_KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "!", "{", "coproc"}
# Commands that run the command named after their own options, with the options that take a value.
RUNNERS = {
    "builtin": (), "nohup": (), "setsid": (),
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
FIND_ACTIONS = {"-exec", "-execdir", "-ok", "-okdir"}
API_VALUE_FLAGS = {"--method", "--header", "--raw-field", "--field", "--jq", "--template",
                   "--preview", "--hostname", "--input", "--cache"}
QUERY = """query($owner:String!,$name:String!,$number:Int!) {
 repository(owner:$owner,name:$name) { pullRequest(number:$number) {
 number state isDraft headRefOid mergeable mergeStateStatus author { __typename login }
 reviews(first:100) { pageInfo { hasNextPage } nodes { state submittedAt author { __typename login } commit { oid } } }
 reviewThreads(first:100) { pageInfo { hasNextPage } nodes { isResolved } }
 } }
}"""


class Block(Exception):
    pass


def command_tokens(command):
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>\n")
    lexer.commenters = ""  # Shell comments are removed with token-boundary awareness below.
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    return list(lexer)


def reject_api_merge(args):
    """Block `gh api` calls that merge a PR; only `gh pr merge` is verified."""
    endpoint, index = "", 0
    while index < len(args):
        token = args[index]
        if token in API_VALUE_FLAGS or re.fullmatch(r"-i*[XHfFqtp]", token):
            index += 2
        elif token.startswith("-"):
            index += 1
        else:
            endpoint = token
            break
    graphql = endpoint.rstrip("/").endswith("graphql")
    if API_MERGE_PATH.search(endpoint) or (graphql and any(MERGE_MUTATION.search(x) for x in args)):
        raise Block(API_MERGE_MESSAGE)


def takes_next(option, value_flags):
    """Whether this option's value is the following word; short options may be clustered."""
    if option.startswith("--"):
        return option in value_flags
    for position, letter in enumerate(option[1:], 1):
        if "-" + letter in value_flags:
            return position == len(option) - 1
    return False


def gh_merge(tokens):
    """Find merge only in command position, including common wrappers."""
    remaining = list(tokens)
    while remaining:
        if remaining[0] == "function" or (remaining[0] == "coproc" and remaining[2:3] == ["{"]):
            del remaining[:2]  # The name; the body follows.
        elif remaining[0] in SHELL_KEYWORDS or re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*=.*", remaining[0]):
            remaining.pop(0)
        else:
            break
    if not remaining:
        return False
    executable = Path(remaining[0]).name
    if executable == "$gh":  # Literal ANSI-C quoting ($'gh') is unsupported, not an escape.
        executable = "gh"
    if executable in {"bash", "sh", "zsh", "dash", "fish"}:
        for index, flag in enumerate(remaining[1:], 1):
            if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", flag) and index + 1 < len(remaining):
                inner = strip_shell_comments(strip_quoted_heredocs(remaining[index + 1]))
                return contains_merge(command_tokens(inner)) or substitution_contains_merge(inner)
        return False
    if executable == "command":
        index = 1
        while index < len(remaining):
            token = remaining[index]
            if token == "--":
                index += 1
                break
            if re.fullmatch(r"-[pVv]+", token):
                if "v" in token or "V" in token:
                    return False  # Only leading lookup options prevent execution.
                index += 1
                continue
            break
        return gh_merge(remaining[index:])
    if executable in RUNNERS:
        index = 1
        while index < len(remaining):
            token = remaining[index]
            if executable == "env":
                split = re.fullmatch(r"(?:-[iv0]*S|--split-string(?:=|$))(.*)", token, re.DOTALL)
                if split:
                    value, following = split[1], index + 1
                    if not value and following < len(remaining):
                        value, following = remaining[following], following + 1
                    split_tokens = command_tokens(strip_shell_comments(value))
                    # env reparses split tokens as its own options/assignments
                    # before choosing the executable; trailing argv is retained.
                    return gh_merge(["env", *split_tokens, *remaining[following:]])
            if token.startswith("-"):
                index += 2 if takes_next(token, RUNNERS[executable]) else 1
            elif re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*=.*", token):
                index += 1
            else:
                break
        if executable == "timeout":
            index += 1  # The duration.
        return gh_merge(remaining[index:])
    # An escaped ";" looks like a separator here, so a later find action can start a segment.
    if executable == "find" or remaining[0].startswith("-"):
        return any(gh_merge(remaining[index + 1:]) for index, token in enumerate(remaining)
                   if token in FIND_ACTIONS and not "".join(remaining[index + 1:index + 2]).startswith("-"))
    if executable == "eval":
        return contains_merge(command_tokens(strip_shell_comments(" ".join(remaining[1:]))))
    if executable != "gh":
        return False
    i = 1
    while i < len(remaining):
        if remaining[i] in {"-R", "--repo"}:
            i += 2
        elif remaining[i].startswith("--repo="):
            i += 1
        else:
            break
    if i < len(remaining) and remaining[i] == "api":
        reject_api_merge(remaining[i + 1:])
        return False
    if i < len(remaining) and remaining[i] == "pr":
        j = i + 1
        while j < len(remaining):
            if remaining[j] in {"-R", "--repo"}:
                j += 2
            elif remaining[j].startswith("--repo="):
                j += 1
            else:
                if remaining[j] == "merge":
                    return True
                break
    return any(remaining[j:j + 2] == ["pr", "merge"] for j in range(i, len(remaining)))


def contains_merge(tokens):
    segment, target = [], False
    for token in tokens + [";"]:
        if token and all(c in ";&|()<>\n" for c in token):
            redirection = REDIRECTION.search(token)
            if token[:redirection.start()] if redirection else token:
                if gh_merge(segment):
                    return True
                segment = []
            elif segment and segment[-1].isdigit():
                segment.pop()  # The file descriptor of this redirection.
            target = bool(redirection)
        elif target:
            target = False  # A redirection target is not part of the command.
        else:
            segment.append(token)
    return False


def check_unreadable(command):
    """Fail closed on an API merge in text the tokenizer cannot read."""
    if re.search(r"\bgh\b.*\bapi\b", command, re.DOTALL) and (
            re.search(r"pulls/[^/\s]+/merge(?![\w-])|repos/[^\s]+/merges(?![\w-])", command)
            or MERGE_MUTATION.search(command)):
        raise Block(API_MERGE_MESSAGE)


def strip_shell_comments(command):
    """Ignore comment quotes while preserving quoted or word-internal # text."""
    output, quote, index, word_start = [], None, 0, True
    while index < len(command):
        char = command[index]
        if char == "\\" and quote != "'" and index + 1 < len(command):
            # The shell removes a backslash-newline pair and joins the two lines.
            if command[index + 1] != "\n":
                output.append(command[index:index + 2])
                word_start = False  # Escaped whitespace belongs to the current word.
            index += 2
            continue
        if char == "#" and quote is None and word_start:
            end = command.find("\n", index)
            if end < 0:
                break
            index = end
            continue
        if char in {"'", '"'}:
            if quote is None:
                quote = char
            elif quote == char:
                quote = None
            word_start = False
        elif quote is None:
            word_start = char.isspace() or char in ";&|()<>"
        output.append(char)
        index += 1
    return "".join(output)


def strip_quoted_heredocs(command):
    """Omit literal quoted heredoc bodies; leave unsupported forms conservative."""
    lines = command.splitlines(keepends=True)
    output, delimiters = [], []
    for line in lines:
        if delimiters:
            delimiter, strip_tabs = delimiters[0]
            candidate = line.rstrip("\r\n").lstrip("\t") if strip_tabs else line.rstrip("\r\n")
            if candidate == delimiter:
                delimiters.pop(0)
            output.append("\n" if line.endswith("\n") else "")
            continue
        output.append(line)
        try:
            lexer = shlex.shlex(strip_shell_comments(line), posix=False, punctuation_chars=";&|()<>")
            lexer.commenters = ""
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            continue
        pending = []
        for index, token in enumerate(tokens[:-1]):
            if token == "<<":
                delimiter = tokens[index + 1]
                strip_tabs = delimiter.startswith("-")
                if strip_tabs:
                    delimiter = delimiter[1:] or (tokens[index + 2] if index + 2 < len(tokens) else "")
                if len(delimiter) >= 3 and delimiter[0] in {"'", '"'} and delimiter[-1] == delimiter[0]:
                    pending.append((delimiter[1:-1], strip_tabs))
                else:
                    pending = []
                    break
        delimiters = pending
    return "".join(output)


def substitution_contains_merge(command):
    """Find literal merge invocations in expanding substitutions, not single quotes."""
    command = strip_shell_comments(command)
    quote, index = None, 0
    while index < len(command):
        char = command[index]
        if quote == "'":
            if char == "'":
                quote = None
            index += 1
            continue
        if char == "\\":
            index += 2
            continue
        if char == "'" and quote is None:
            quote = "'"
            index += 1
            continue
        if char == '"':
            quote = None if quote == '"' else '"'
            index += 1
            continue
        if char == "`":
            end = index + 1
            while end < len(command):
                if command[end] == "\\":
                    end += 2
                elif command[end] == "`":
                    break
                else:
                    end += 1
            inner = strip_shell_comments(command[index + 1:end])
            try:
                if contains_merge(command_tokens(inner)) or substitution_contains_merge(inner):
                    return True
            except ValueError:
                check_unreadable(inner)
                if re.search(r"\bgh\b.*\bpr\s+merge\b", inner):
                    return True
            index = end + 1
            continue
        if command.startswith("$(", index):
            end, depth = index + 2, 1
            while end < len(command) and depth:
                if command[end] == "\\":
                    end += 2
                    continue
                depth += (command[end] == "(") - (command[end] == ")")
                end += 1
            inner = strip_shell_comments(command[index + 2:end - 1 if depth == 0 else end])
            try:
                if contains_merge(command_tokens(inner)) or substitution_contains_merge(inner):
                    return True
            except ValueError:
                check_unreadable(inner)
                if re.search(r"\bgh\b.*\bpr\s+merge\b", inner):
                    return True
            index = end
            continue
        index += 1
    return False


def parse_command(command, environment):
    command = strip_shell_comments(strip_quoted_heredocs(command))
    if substitution_contains_merge(command):
        raise Block("merge commands in substitutions are unsupported; use one direct gh pr merge command")
    try:
        tokens = command_tokens(command.strip())
    except ValueError:
        check_unreadable(command)
        if re.search(r"\bgh\b.*\bpr\s+merge\b", command):
            raise Block("cannot parse the merge command; use one direct gh pr merge command")
        return None
    if not contains_merge(tokens):
        return None
    if any(t and all(c in ";&|()<>\n" for c in t) for t in tokens):
        raise Block("compound/wrapped merge commands are unsupported; use one direct gh pr merge command")
    env = environment.copy()
    while tokens and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*=.*", tokens[0]):
        key, value = tokens.pop(0).split("=", 1)
        if key not in {"GH_REPO", "GH_HOST"}:
            raise Block("only GH_REPO/GH_HOST assignments are supported before a direct merge")
        env[key] = value
    if not tokens or tokens[0] != "gh":
        raise Block("wrapped/absolute-path merges are unsupported; use one direct gh pr merge command")
    repo = None

    def repository_option(index):
        nonlocal repo
        token = tokens[index]
        if token in {"-R", "--repo"}:
            if index + 1 >= len(tokens):
                raise Block(f"{token} needs a repository value")
            value, following = tokens[index + 1], index + 2
        elif token.startswith("--repo="):
            value, following = token.split("=", 1)[1], index + 1
        else:
            return None
        if repo is not None or not value:
            raise Block("provide exactly one repository value")
        repo = value
        return following

    # Parse in command order: a value belonging to --body/--subject is never a flag.
    i = 1
    for command_word in ("pr", "merge"):
        while i < len(tokens) and tokens[i] != command_word:
            following = repository_option(i)
            if following is None:
                raise Block(f"unsupported global command option {tokens[i]}; use direct gh pr merge")
            i = following
        if i >= len(tokens):
            raise Block("use a direct gh pr merge command")
        i += 1
    target, pin, method = None, None, None
    methods = {"--squash": "squash", "-s": "squash", "--merge": "merge", "-m": "merge", "--rebase": "rebase", "-r": "rebase"}
    values = {"--match-head-commit", "--body", "--subject", "-b", "-t"}
    while i < len(tokens):
        token = tokens[i]
        following = repository_option(i)
        if following is not None:
            i = following
        elif token in methods:
            if method is not None:
                raise Block("provide exactly one merge method")
            method = methods[token]
            i += 1
        elif token in {"--delete-branch", "-d"}:
            i += 1
        elif token in values or any(token.startswith(flag + "=") for flag in values if flag.startswith("--")):
            if "=" in token:
                flag, value = token.split("=", 1)
                i += 1
            else:
                flag = token
                if i + 1 >= len(tokens):
                    raise Block(f"{flag} needs a value")
                value = tokens[i + 1]
                i += 2
            if flag == "--match-head-commit":
                if pin is not None:
                    raise Block("provide the head pin only once")
                pin = value
        elif token.startswith("-"):
            raise Block(f"unsupported merge option {token}; auto/admin merges are not guarded")
        elif target is None:
            target = token
            i += 1
        else:
            raise Block("use a PR number or URL and supported merge options")
    if not pin or not SHA.fullmatch(pin):
        raise Block("pass --match-head-commit with the full reviewed head SHA")
    return target, repo, pin.lower(), env


def json_pages(text):
    """Decode the back-to-back JSON documents printed by `gh api --paginate`."""
    decoder, pages, index, text = json.JSONDecoder(), [], 0, text.strip()
    while index < len(text):
        page, index = decoder.raw_decode(text, index)
        pages.append(page)
        while index < len(text) and text[index].isspace():
            index += 1
    return pages


def run_gh(args, cwd, env, *, allow_no_checks=False, paginated=False):
    try:
        result = subprocess.run(["gh", *args], cwd=cwd, env=env, text=True,
                                capture_output=True, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Block(f"could not obtain GitHub evidence ({type(exc).__name__})") from exc
    if result.returncode:
        if allow_no_checks and result.returncode == 1 and re.search(
                r"^no required checks reported(?: on .*)?\s*$", result.stderr.strip(), re.I):
            return []
        raise Block("GitHub evidence lookup failed; check gh authentication, target and network")
    try:
        return json_pages(result.stdout) if paginated else json.loads(result.stdout)
    except (ValueError, TypeError) as exc:
        raise Block("GitHub returned incomplete or invalid evidence") from exc


def repo_parts(value, default_host):
    match = REPOSITORY.fullmatch(value or "")
    if not match:
        raise Block("repository must be [HOST/]OWNER/REPO")
    return match.group("host") or default_host, match.group("owner"), match.group("name")


def target_parts(target):
    if target is None or re.fullmatch(r"[1-9][0-9]*", target):
        return None
    parsed = urlsplit(target)
    match = re.fullmatch(r"/([^/]+)/([^/]+)/pull/([1-9][0-9]*)/?", parsed.path)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.port or parsed.query or parsed.fragment or not match:
        raise Block("target must be a positive PR number or HTTPS pull request URL")
    owner, name, number = match.groups()
    return (parsed.hostname, owner, name), int(number)


def config_for(cwd):
    installed = Path(__file__).resolve().parents[1] / "yb-hooks.json"
    try:
        policy = json.loads(installed.read_text(encoding="utf-8")) if installed.is_file() else {}
        if not isinstance(policy, dict) or not isinstance(policy.get("project_reviewers_only", False), bool):
            raise Block("invalid installed hook policy")
        result = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd,
                                capture_output=True, text=True, timeout=5, check=False)
        project = Path(result.stdout.strip()) / ".claude" / "yb-hooks.json"
        has_project = result.returncode == 0 and project.is_file()
        if policy.get("project_reviewers_only") and not has_project:
            raise Block("this installation uses project reviewers only; configure trusted_reviewers in the repository's .claude/yb-hooks.json")
        config = json.loads(project.read_text(encoding="utf-8")) if has_project else policy
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise Block("configure trusted_reviewers in .claude/yb-hooks.json before merging") from exc
    if not isinstance(config, dict):
        raise Block("hook configuration must be a JSON object")
    reviewers, teams = config.get("trusted_reviewers", []), config.get("trusted_teams", [])
    if not isinstance(reviewers, list) or any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_-]+(?:\[bot\])?", x) for x in reviewers):
        raise Block("trusted_reviewers must list exact approved GitHub account logins")
    if not isinstance(teams, list) or any(not isinstance(x, str) or not TEAM.fullmatch(x) for x in teams):
        raise Block('trusted_teams must list teams as "org/team-slug"')
    if not reviewers and not teams:
        raise Block("trusted_reviewers or trusted_teams must name at least one approver")
    return {x.casefold() for x in reviewers}, list(dict.fromkeys(x.casefold() for x in teams))


def team_members(teams, host, cwd, env):
    """Logins of the human members of each trusted team, read once per hook run."""
    members = set()
    for team in teams:
        org, slug = team.split("/")
        pages = run_gh(["api", "--hostname", host, "--paginate",
                        f"orgs/{org}/teams/{slug}/members?per_page=100"], cwd, env, paginated=True)
        if not pages or any(not isinstance(page, list) or any(not isinstance(x, dict) for x in page)
                            for page in pages):
            raise Block(f"GitHub returned incomplete members for team {team}")
        members.update(actor_identity({"__typename": "User", "login": x.get("login")})
                       for page in pages for x in page if x.get("type") == "User")
    return members


def actor_identity(actor):
    """Keep bot and human namespaces distinct across GraphQL/REST spellings."""
    if not isinstance(actor, dict):
        raise Block("review evidence has no typed actor identity")
    kind, login = actor.get("__typename"), actor.get("login")
    if not isinstance(login, str) or not re.fullmatch(r"[A-Za-z0-9_-]+(?:\[bot\])?", login):
        raise Block("review evidence has an invalid actor login")
    login = login.casefold()
    if kind == "Bot":
        return login if login.endswith("[bot]") else login + "[bot]"
    if kind == "User" and not login.endswith("[bot]"):
        return login
    raise Block("review evidence has an unknown or inconsistent actor type")


def review_time(value):
    if not isinstance(value, str):
        raise Block("a decisive review is missing its submission time")
    try:
        instant = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
    except ValueError as exc:
        raise Block("a decisive review has an invalid submission time") from exc
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise Block("a decisive review time must include its timezone")
    return instant.astimezone(timezone.utc)


def current_branch(cwd, env):
    try:
        result = subprocess.run(["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
                                cwd=cwd, env=env, capture_output=True, text=True,
                                timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Block("cannot resolve the current branch; pass a PR number or URL") from exc
    branch = result.stdout.strip()
    if result.returncode or not branch or branch.startswith("-") or any(c in branch for c in "\r\n"):
        raise Block("no current branch is available; pass a PR number or URL")
    return branch


def validate_evidence(pr, trusted, expected_head):
    if not isinstance(pr, dict) or pr.get("state") != "OPEN" or pr.get("isDraft") is not False:
        raise Block("the PR must be open and ready for review")
    head = pr.get("headRefOid", "").lower()
    if head != expected_head:
        raise Block("the requested head pin is stale; review the current head before merging")
    if pr.get("mergeable") != "MERGEABLE":
        raise Block("GitHub has not confirmed this PR is mergeable")
    if pr.get("mergeStateStatus") not in {"CLEAN", "HAS_HOOKS"}:
        raise Block("GitHub reports blocked, incomplete or nonpassing merge conditions")
    latest, times = {}, {}
    for group in ("reviews", "reviewThreads"):
        data = pr.get(group)
        if not isinstance(data, dict) or data.get("pageInfo", {}).get("hasNextPage") is not False or not isinstance(data.get("nodes"), list):
            raise Block("review evidence is incomplete or exceeds the 100-item guard limit")
    if any(thread.get("isResolved") is not True for thread in pr["reviewThreads"]["nodes"]):
        raise Block("resolve and answer every review thread before merging")
    for review in pr["reviews"]["nodes"]:
        state = review.get("state")
        if state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            login = actor_identity(review.get("author"))
            submitted = review_time(review.get("submittedAt"))
            if login in times and submitted == times[login]:
                old = latest[login]
                if (old.get("state"), old.get("commit")) != (state, review.get("commit")):
                    raise Block("conflicting decisive reviews have the same submission time")
            elif login not in times or submitted > times[login]:
                latest[login], times[login] = review, submitted
    if any(x.get("state") == "CHANGES_REQUESTED" for x in latest.values()):
        raise Block("a reviewer still requests changes")
    author = actor_identity(pr.get("author"))
    if not any(login in trusted and login != author and review.get("state") == "APPROVED"
               and (review.get("commit") or {}).get("oid", "").lower() == head
               for login, review in latest.items()):
        raise Block("no trusted non-author APPROVED review exists for the exact current head")


def gate(payload, environment=None):
    command = payload.get("tool_input", {}).get("command", "")
    if not isinstance(command, str):
        raise Block("invalid Bash hook input")
    parsed = parse_command(command, environment or os.environ)
    if parsed is None:
        return
    target, explicit_repo, pin, env = parsed
    cwd = payload.get("cwd")
    if not cwd or not Path(cwd).is_dir():
        raise Block("a valid working directory is required")
    trusted, teams = config_for(cwd)
    default_host = env.get("GH_HOST", "github.com")
    if not re.fullmatch(r"[A-Za-z0-9.-]+", default_host):
        raise Block("GH_HOST must be a hostname")
    url_target = target_parts(target)
    configured_repo = explicit_repo or env.get("GH_REPO")
    repository = repo_parts(configured_repo, default_host) if configured_repo else None
    if url_target:
        url_repo, number = url_target
        if explicit_repo and repository != url_repo:
            raise Block("PR URL and explicit repository disagree")
        repository = url_repo
    else:
        if repository is None:
            current = run_gh(["repo", "view", "--json", "nameWithOwner,url"], cwd, env)
            repository = repo_parts(current.get("nameWithOwner"), urlsplit(current.get("url", "")).hostname or default_host)
        number = int(target) if target and re.fullmatch(r"[1-9][0-9]*", target) else None
    host, owner, name = repository
    full_repo = f"{host}/{owner}/{name}"
    if number is None:
        # Unlike `gh pr merge`, `gh pr view --repo` requires a selector. Keep the
        # resolved repository and explicitly select the actual checkout branch.
        branch = current_branch(cwd, env)
        view = run_gh(["pr", "view", branch, "--repo", full_repo, "--json", "number"], cwd, env)
        number = view.get("number")
    if not isinstance(number, int) or number <= 0:
        raise Block("a positive pull request number is required")
    response = run_gh(["api", "graphql", "--hostname", host, "-f", f"query={QUERY}",
                       "-F", f"owner={owner}", "-F", f"name={name}", "-F", f"number={number}"], cwd, env)
    if response.get("errors"):
        raise Block("GitHub returned partial review evidence")
    pr = (response.get("data", {}).get("repository") or {}).get("pullRequest")
    if not isinstance(pr, dict) or pr.get("number") != number:
        raise Block("GitHub returned a different or missing PR")
    validate_evidence(pr, trusted | team_members(teams, host, cwd, env), pin)
    checks = run_gh(["pr", "checks", str(number), "--repo", full_repo, "--required", "--json", "name,state,bucket"], cwd, env, allow_no_checks=True)
    if not isinstance(checks, list) or any(x.get("bucket") not in {"pass", "skipping"} for x in checks):
        raise Block("required CI checks must pass before merging")
    fresh = run_gh(["pr", "view", str(number), "--repo", full_repo, "--json", "headRefOid"], cwd, env)
    if fresh.get("headRefOid", "").lower() != pin:
        raise Block("the head changed during verification; review the new head")


def main():
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise Block("invalid hook input")
        gate(payload)
    except (Block, ValueError, TypeError, AttributeError) as exc:
        print(f"yb-merge-gate: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
