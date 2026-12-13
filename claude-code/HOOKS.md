# Optional Claude Code hooks

These hooks are opt-in guardrails for Claude Code Bash merges, project checks and reviewer shell writes. They do not install with the skills, do not run in Codex, and do not replace GitHub branch protection or repository rulesets. They never request reviews, post comments, or merge a PR themselves.

## Install or repair

Requires Python 3.10+, Git, and authenticated `gh` for merge checks. No `jq`, `bc`, or third-party Python package is needed. The installer uses exec-form `command` plus `args` with `onFailure: "block"`, so Python paths need no shell quoting and invocation failures block instead of silently bypassing the check. Choose a user installation or an existing project:

```sh
python3 scripts/install_hooks.py --user --trusted-reviewer 'your-reviewer-account' --dry-run
python3 scripts/install_hooks.py --user --trusted-reviewer 'your-reviewer-account' --update
# Or install only for one project:
python3 scripts/install_hooks.py --project /path/to/project --trusted-reviewer 'your-reviewer-account' --dry-run
```

For a user installation that must use each project’s configured reviewers only, use `--user --project-reviewers-only --update`. This stores `project_reviewers_only: true`, removes the global reviewer list, and requires every merging repository to provide its own `.claude/yb-hooks.json` with an explicit `trusted_reviewers` list. A project cannot disable the installed project-only policy. No project file is created by that option.

To trust a GitHub team instead of fixed logins, add `"trusted_teams": ["org/team-slug"]` to `yb-hooks.json` by hand; either list may be empty if the other is not. The hook reads each team once per run with `gh api orgs/ORG/teams/SLUG/members --paginate` on the pull request's host. GitHub includes members of child teams, and bots cannot be team members, so list bots in `trusted_reviewers`. The token needs the `read:org` scope and must be able to see the team ([List team members](https://docs.github.com/en/rest/teams/members#list-team-members), checked 12 December 2026). A failed or incomplete team lookup blocks the merge, even when a listed login has approved. `--update` keeps `trusted_teams`; `--project-reviewers-only` removes it from the user configuration.

Repeat `--trusted-reviewer` for multiple exact GitHub logins when a global or project-specific list is intended. Choose the actual trusted human or bot account; a mention such as `@codex` is not an account login. An installation without reviewers is permitted and blocks merges until configured. `--update` backs up changed settings/configuration and managed hook files outside skill discovery. It retires the two legacy YB `.sh` hooks and their exact settings entries, preserving other hook entries and unrelated settings. `--dry-run` writes nothing. `--home /path` with `--user` supports isolated installation; the default is the current home.

Configuration is `.claude/yb-hooks.json` under the installation base:

```json
{
  "trusted_reviewers": ["your-reviewer-account"],
  "check_timeout_seconds": 120
}
```

A repository's `.claude/yb-hooks.json` takes precedence for merge trust. Use a bare login for a human and `login[bot]` for a bot. GraphQL actor type is checked before bot normalization; a human with the same bare login cannot substitute for a trusted bot. Review that configuration as code. Restart Claude Code after installation or use its hook settings UI to confirm the active commands. Project and user hooks can both run; prefer one scope for these hooks.

## Merge checks

The merge hook accepts one direct command with a PR number, HTTPS PR URL, or the current branch's PR:

```sh
gh pr merge 123 --repo OWNER/REPO --squash --match-head-commit FULL_REVIEWED_HEAD_SHA
```

Supported options are `--repo`/`-R` (including `[HOST/]OWNER/REPO`), one merge method, delete-branch, subject/body, and the full 40-character head pin. Values for subject/body are consumed as text, even when they resemble repository or method flags. Simple leading `GH_REPO` and `GH_HOST` assignments are resolved; explicit repository selection and URL conflicts are checked. The hook reads the exact host/repository/PR, requires an open, non-draft, mergeable PR, a trusted non-author `APPROVED` review on that head, no outstanding latest `CHANGES_REQUESTED` decision from any reviewer, and no unresolved review threads. A later comment does not clear a change request. Dismissed reviews, issue comments, and reactions never count as approval.

GitHub must report merge state `CLEAN` or `HAS_HOOKS`, as well as no merge conflicts. Required CI checks must pass or be skipped as accepted by GitHub. An explicit “no required checks reported” result is allowed only after that server merge-state check; missing checks can otherwise be absent from the CLI’s returned list. `BLOCKED`, `BEHIND`, `UNKNOWN`, `UNSTABLE`, and unrecognized states block. This deliberately conservative rule can also stop a PR because of optional failing checks or a merge queue; those workflows require their repository’s documented server-enforced process rather than an automatic exception in this guard. API errors, pending/failing checks, incomplete evidence, or more than 100 reviews/threads block the merge. Review submission times are compared as timezone-aware instants; missing, malformed or conflicting same-time decisive evidence blocks. Current-branch lookup supplies the local branch explicitly to `gh pr view` while retaining the selected repository. The head is read again after checks, and `--match-head-commit` protects against a pushed commit between the hook and the merge.

Compound commands (including loops, conditionals, groups, shell functions and commands with redirections), shells run with `-c`, the command runners `builtin`, `command`, `env`, `exec`, `find -exec`, `nice`, `nohup`, `setsid`, `stdbuf`, `sudo`, `time`, `timeout` and `xargs`, command substitutions, `--auto`, `--admin`, and unrecognized merge options stop with an instruction to use a supported direct command. Ordinary `echo`/commit-message prose mentioning the command is ignored. Literal bodies of quoted heredocs are ignored; unquoted or otherwise unsupported heredocs containing executable-looking merge commands may be conservatively rejected. Do not rewrite a rejected command to evade the guard.

The hook also blocks `gh api` calls whose endpoint matches `pulls/N/merge` (including the read-only `GET`; use `gh pr view --json state,mergedAt` instead) or `repos/OWNER/REPO/merges`, and `gh api graphql` calls whose arguments contain `mergePullRequest`, `enablePullRequestAutoMerge`, `enqueuePullRequest` or `mergeBranch`, with "direct API merges are not guarded; use gh pr merge".

This parser is deliberately finite. Other command runners (for example `ssh`, `watch`, `parallel` or `flock`), words that `xargs` or `find` supply at run time, commands a shell reads from input (`| sh`), aliases, arbitrary scripts, other executables such as `curl`, moving a branch through `git push` or the `git/refs` endpoint, and GraphQL queries read from a file, variable, heredoc or `--input` are outside its coverage. The hook matches the Bash tool; PowerShell tool calls are outside this parser, including on Windows hosts that use PowerShell as their primary shell. Review dismissal or CI changes can race the hook; only GitHub protection enforces those conditions at the server. Use required reviews/checks and stale-approval dismissal in branch protection for enforcement.

## Reviewer shell guard

`yb_reviewer_bash.py` installs with the other hooks. It acts only when the hook input's `agent_type` is `yb-reviewer` or `yb-ui-reviewer`, the agents used by the code, security and frontend reviewer skills. Every other Bash call passes unchanged. [Hook input reference](https://code.claude.com/docs/en/hooks) (checked 2026-12-13).

For those two agents it blocks, outside temporary folders: output redirection, `tee`, `rm`, `rmdir`, `mv`, `cp`/`ln` destinations, `touch`, `mkdir`, `truncate`, `chmod`, `chown`, `dd`, `patch`, `sed -i` or `-I`, `perl -i`, `tar` extraction and `find -delete`/`-exec`. It blocks `git commit`, `push` and other writing `git` commands (including a forced or `source:destination` `fetch`), `gh pr checkout`, `gh co` and `gh pr merge`, and shells that read commands from input. `git` commands that only read are allowed, and `git -C` into a temporary copy may write there.

Temporary folders are `$TMPDIR` and `/tmp`. Write the path out in the command: other variables and `cd` are not followed, so `cd "$TMPDIR/copy" && echo x > file` is blocked, and so is writing through `$TMPDIR` after the command gives it a new value. A wildcard is allowed only when the folder written before it is itself temporary, and removal needs that folder to be below the temporary root. A repository that sits inside a temporary folder stays protected.

It is a guard, not a sandbox. It does not detect writes by interpreters (`python -c`, `node -e`, `awk`), build tools, test runs, scripts, a program's own output option (`sort -o`, `curl -o`), MCP tools or PowerShell. Tests only parse commands; the hook has not been run inside a live Claude Code session, and Windows is unverified.

## Project checks on Stop

The Stop hook runs only when the repository opts in with a regular executable `.claude/yb-check.sh`. The script is trusted project code and runs from the repository root; inspect it before enabling. A POSIX shell environment is needed for this `.sh` convention. Example:

```sh
#!/bin/sh
set -eu
python3 scripts/validate.py
python3 -m unittest discover -s tests -q
```

Keep the script focused on checks appropriate for that project. The hook applies to every role in that repository, rather than inferring which skill ran. It fingerprints HEAD, index state, unstaged changes, untracked nonignored file contents, and the check script. Untracked files over 1 MiB are fingerprinted by path, size and modification time, not contents, so large datasets do not slow every Stop; an edit that preserves both size and modification time is not noticed until something else changes. A stable successful state runs once per Claude session; failures and checks that change files are never cached as success. Any dirty submodule disables caching, because Git’s superproject diff does not describe its changing file contents. Ignored dependency/build outputs are outside the fingerprint, so use a new session after changing the tool environment without changing tracked inputs.

Checks default to 120 seconds. Installation-local `.claude/yb-hooks.json` supplies defaults; the project config overrides them. `check_timeout_seconds` must be finite and within 1–300 seconds. On Windows the `.sh` check runs through `CLAUDE_CODE_GIT_BASH_PATH` or discovered Bash; missing Bash is reported as a blocked check. Windows process-tree termination is covered by mocked tests, not native runtime evidence. Timeout stops the check's process group on POSIX and attempts process-tree termination on Windows. A failed check blocks the first Stop with bounded diagnostic output and tells the agent to fix it or state the failure and the command in its final message. On the subsequent `stop_hook_active` turn the hook does not rerun the check and permits finishing, preventing an infinite loop; if the last run in that session failed, it shows the user a `systemMessage` warning. Claude does not see stderr from a hook that exits 0 ([hooks reference](https://code.claude.com/docs/en/hooks), checked 12 December 2026), so that warning is for the user. The agent must not claim validation passed. A missing executable check script means no project checks ran.

## Evidence and removal

Tests execute hook entrypoints against local Git fixtures and a stub `gh`; no real PR is merged. They cover review states, trust, exact-head matching, target selection, required checks, failures, Stop caching, recursion, and timeout. Installation tests use disposable homes/projects.

To disable, remove only the Python hook entries whose `args` point to `yb_merge_gate.py`, `yb_reviewer_bash.py` and `yb_stop_check.py` from the selected `.claude/settings.json`. A verified equivalent Homebrew `opt` path is preferred when installation runs from a versioned Cellar interpreter. After replacing the Python installation or major version, rerun the installer with `--update`; no interpreter path is guaranteed to survive removal. The backup contains previous settings and retired scripts; restoring the entire settings file also restores its other settings as of that backup, so compare before restoring.

Configuration and hook semantics checked on 1 November 2026 against the [Claude Code hooks reference](https://code.claude.com/docs/en/hooks), [GitHub CLI merge reference](https://cli.github.com/manual/gh_pr_merge), and [checks reference](https://cli.github.com/manual/gh_pr_checks). Local checks and hooks are evidence aids; approval and deployment authority still come from the user and repository policy.

The installers accept only verified macOS root aliases (`/tmp`, `/var`, `/etc` to their `/private` targets); arbitrary nested or user-controlled symlinks and traversal remain rejected.
