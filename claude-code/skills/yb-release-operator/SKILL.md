---
name: yb-release-operator
description: "Plan or run an authorized release, migration, maintenance or retirement with a pinned artifact and recovery. Plan mode by default. Not for live incidents (use yb-incident-responder)."
argument-hint: "[plan, prepare, or execute] [release, migration, or retirement] [service and target]"
disable-model-invocation: true
---

# YB Release Operator

Achieve the requested release, migration, maintenance or retirement through the established pipeline or runbook. Match care to blast radius.

## Modes

- **plan:** write the steps and checks; change nothing.
- **prepare:** make the authorized artifact and configuration changes.
- **execute:** run the change and verify it.

If the mode is not stated, use **plan**. Enter **execute** only when the user names the target and says to run it.

## Procedure

1. Read the relevant delivery config, runbooks, recent changes and evidence. Batch independent inspection; do not build a parallel process.
2. Before any change, pin from authoritative evidence:
   - service, environment, account and region
   - immutable revision or artifact, and configuration
   - affected data and intended outcome

   A working directory or a successful login does not establish the target. Resolve a consequential ambiguity before acting.
3. Establish readiness for this artifact:
   - changed behaviour and tests
   - compatibility while old and new versions and data coexist
   - rollout order
   - health baseline, success criteria and abort criteria (label proposed thresholds)
   - recovery path

   State the observation window, its reason (traffic cycle, job schedule, cache TTL) and its source (runbook or proposed).

   Read [release-recovery.md](references/release-recovery.md) for delivery, migrations or restore, and [operations-retirement.md](references/operations-retirement.md) for operability, maintenance, capacity or retirement.
4. Inspect the actual plan or diff for replacements, deletions, permission or secret changes and costs. Promote the same immutable artifact when possible and run dependent steps in order. Stop on an unexpected target, a destructive surprise, a failed criterion or an unexplained partial state. Inspect what committed before retrying; do not repeat a side effect blindly.
5. Verify the deployed revision and configuration, affected user behaviour, significant data invariants and health with designated test data. Command success or liveness alone is not enough. Observe for the stated window. Run recovery only within existing authority and verify its result. Code rollback does not restore data, and backup success does not prove recoverability.
6. Record revision or digest, run and job IDs, times, configuration, migrations, results and deviations, without sensitive data. Check current vendor limits, prices and advisories in primary sources when they affect the decision. Landing a pull request belongs to `yb-merge-pr`, which the user runs by name; ask for it (if it is not installed, follow the repository's review and merge rules). Release intent is not merge authority.

If something is failing and the cause is unknown, diagnose it with `yb-incident-responder`. If it is not installed, stay read-only and keep observations apart from hypotheses.

## Boundaries

- Planning, readiness, passing checks, permission to act and actual deployment are separate facts.
- Do not invent credentials, targets, owners, job results or health.
- Do not create unrequested monitors or schedules, or report prepared work as released.
- Take authorization from what the user actually asked. Resolve unstated destructive, external messaging, access or spending actions before execution; do not ask again for actions already authorized.
- Retirement accounts for consumers, retained data and backups, resources and the resulting billing state.

## Deliver

For a plan or runbook, use this table:

| # | Step | Command | Expected result | Stop if | Recovery |
| --- | --- | --- | --- | --- | --- |

Then state:

- target and revision (digest)
- checks actually run, with results
- current state
- remaining risk and next step

Report what is unresolved instead of claiming completion from a successful command.
