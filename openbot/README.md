# OpenBot edition

For [OpenBot](https://github.com/nightly-labs/openbot) agents. Each skill is a spec-only folder: `SKILL.md` with `name` (the folder name) and `description`, plus Markdown references. It has no Claude fork fields and no Codex `agents/openai.yaml`, so one copy works for every provider an agent uses.

## Add skills to an agent

In the agent's Skills panel, add a skill from GitHub with a folder link. One link can list all thirteen; pick the ones the agent needs:

```text
https://github.com/yshbhrdwj/yb-engineering-skills/tree/main/openbot/skills
https://github.com/yshbhrdwj/yb-engineering-skills/tree/main/openbot/skills/yb-software-engineer
```

OpenBot copies an installed skill into both `.agents/skills/` and `.claude/skills/` of that agent's workspace, so it keeps working when the agent's model or backup model changes provider. Menu names may differ between OpenBot releases.

Skills in `~/.agents/skills/` are shared by every agent on the computer. Use the per-agent install above when roles should differ; the source installer's `--target codex` writes the shared folder.

## One role per agent

| Agent role | Skills |
| --- | --- |
| Principal engineer or architect | `yb-solution-architect`, `yb-product-strategist`, `yb-security-privacy` |
| Engineer | `yb-software-engineer` |
| Front-end engineer | `yb-frontend-engineer`, `yb-web-design-system`, `yb-mobile-design-system` |
| Reviewer, tester and release | `yb-code-reviewer`, `yb-frontend-reviewer`, `yb-qa-engineer`, `yb-security-privacy`, `yb-merge-pr`, `yb-release-operator`, `yb-incident-responder` |

A separate reviewer agent provides the independence that Claude Code gets from a forked reviewer. Give it the requirements and raw artifacts, not the author's conclusions. See the [handoffs](../SDLC-WORKFLOW.md).

## Limits

Skills inherit the agent's model, tools and permission level (Workspace only, Ask first or Full access). They grant nothing: a plan, review or passing check is not permission to merge, release, spend or message anyone. The optional Claude hooks are not part of this edition. The format was checked against OpenBot's skill reader and GitHub skill source; behavior inside the app has not been measured.
