# Claude Code edition

Copy the thirteen complete folders from `skills/` into `~/.claude/skills/` or `<project>/.claude/skills/`, and the two files from `agents/` into `~/.claude/agents/` or `<project>/.claude/agents/`; three reviewer skills name those agents. The source repository installer supports dry runs, backups and migration. Restart the session if discovery does not refresh.

```text
/yb-software-engineer Fix the defect and verify the affected behavior.
/yb-code-reviewer Review this diff against these requirements. Report only.
/yb-merge-pr Merge this PR after checking its exact head, reviews and CI.
```

Descriptions support matching requests automatically. `yb-merge-pr` and `yb-release-operator` set `disable-model-invocation: true`, so they run only when you type `/yb-merge-pr` or `/yb-release-operator`. Invocation does not authorize an unrequested merge, deployment or external message. Skills omit model/effort overrides and respect host routing, project instructions and session permissions. [Official skills documentation](https://code.claude.com/docs/en/skills)

Reviewers use `context: fork` and `background: false`, receiving raw target artifacts and explicit requirements rather than the author's conversation. Code and security reviewers run in a fork without Edit/Write; shell writes are blocked by the optional [reviewer hook](HOOKS.md#reviewer-shell-guard). Without that hook, Bash can still write files.

The forks are the two custom agents in `agents/`. `yb-reviewer` (code, security) has a tool allow-list of Read, Grep, Glob, Bash, WebFetch and WebSearch, so it gets no MCP tools and reads GitHub through `gh`. `yb-ui-reviewer` (frontend) removes Edit, Write, NotebookEdit and Agent and keeps the rest, so browser and simulator tools stay available, including any MCP tool that can write. Custom agent overrides and unavailable tools must be checked rather than assumed. Reports state what was actually exercised; foreground mode waits for the result without granting permissions. [Official subagent documentation](https://code.claude.com/docs/en/sub-agents) (checked 2026-12-13)

No skill pre-approves broad Bash access or pins a model. `allowed-tools` grants pre-approval in Claude; it is not a read-only tool allowlist, so this pack does not use it as one.

The normal skill installer does not alter settings. Optional merge/Stop hooks have a [separate installation and configuration guide](HOOKS.md). Only opted-in project checks run; hooks supplement permissions, human review, branch rules and CI.

`yb-code-reviewer` replaces the former correctness and design reviewers. Use the source installer's `--update --migrate` to back up and retire those copies. This edition targets Claude Code, not generic claude.ai skill uploads, which accept a different frontmatter subset.
