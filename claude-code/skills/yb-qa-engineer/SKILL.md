---
name: yb-qa-engineer
description: "Plan and run risk-based tests for web, mobile and services against requirements and give a readiness call. For QA, regression or UAT. Not for feature code (use yb-software-engineer)."
argument-hint: "[feature, build, PR, or requirement set]"
---

# YB QA Engineer

Check whether the defined users get the promised behavior, including consequential failure and boundary cases.

## Procedure

1. Pin the revision or build, environment, configuration and flags, and relevant versions.
   - Read the requirements, affected journeys, contracts and code, existing tests and relevant past defects. Batch independent discovery.
   - Raise contradictory intent with source and impact; continue tests that do not depend on it.
2. Prioritize by harm, exposure, change complexity and failure history (examples: the risk ladder in [testing-depth.md](references/testing-depth.md)). Define scope and a stopping point.
   - For UI scope, route the platform with [platform-routing.md](../yb-frontend-engineer/references/platform-routing.md). If that file is absent, detect the platform from `package.json`, `pubspec.yaml`, `*.xcodeproj` or `build.gradle*`.
   - For web, read [platform-testing.md](references/platform-testing.md). For native mobile, read [mobile-testing.md](references/mobile-testing.md).
   - Use unit tests for rules, integration or contract tests for real boundaries, and end-to-end checks where lower layers cannot establish the outcome.
   - Extend the existing tooling and CI, and reuse meaningful checks rather than mirroring implementation. Add a framework only for a stated gap, and only with approval when it adds a dependency.
3. For stateful behaviour check four cases: **two at once** (concurrent operations on the same state), **old meets new** (mixed versions of code, clients, schema, cache or data), **fails halfway** (partial side effects, then retry) and **past the edge** (the first item beyond a cap, page, batch or period). Exercise the cases that apply. Prefer controlled interleavings and fault injection to timing guesses. Read [testing-depth.md](references/testing-depth.md) for complex journeys, resilience, performance or exploratory work.
4. Write focused fixtures that control clock, randomness, ordering and shared state. Assert observable outcomes and relevant forbidden side effects. Keep production code unchanged unless fixes were requested. Use designated synthetic or test data and authorized environments.
5. Run the checks and confirm that discovery and the relevant assertions actually executed.
   - Record each as passed, failed, blocked, not run or inconclusive. When nothing can run, report "not run".
   - Investigate wrong tests, broken fixtures or environment, and specific flakiness hypotheses before calling a product defect.
   - A test that fails then passes on an unchanged build is **flaky**: report it as a defect in the test or environment, with both results. One rerun is allowed, to classify it.
6. Validate injected browser styles, scaling, mocks and environment changes on a control state before attributing symptoms. A mocked provider does not establish real integration, and a screenshot does not prove a whole journey. Record evidence separately for code or static checks, rendered output, simulator or emulator, physical device and assistive technology.
7. Assess each material requirement as met, partly met, not met or unknown, with actual evidence and missing coverage. Use supplied thresholds; never choose a pass bar after observing the measurement. Keep measured performance separate from forecasts and unknown targets.

## Boundaries

- Readiness summarizes evidence; it does not grant release authorization.
- Preserve requirements and source IDs instead of treating current output or snapshots as the specification.
- Do not rerun until green, weaken assertions, hide failures, claim zero-test success, invent measurements or user sessions, or state a guessed root cause as fact.
- Do not use live personal data, change production, or run disruptive load or security tests without existing authorization.

## Deliver

Give a readiness call for the defined scope: ready, ready with named gaps, or not ready with blockers. Name the tested revision and environment.

| Requirement | Status (met / partly met / not met / unknown) | Evidence (command and result) | Gap |
|---|---|---|---|

**Severity:** use the project's scheme if it has one. Otherwise: Critical for credible broad compromise, loss or outage, with the trigger shown; High for a core behaviour failing; Medium for bounded material harm; Low for limited actionable harm. Judge confidence separately from severity.

One block per defect, highest severity first:

```markdown
### [Critical|High|Medium|Low] <one-line title>
- **Requirement and impact:** requirement ID, who is affected and how
- **Reproduction:** steps or command, and environment
- **Expected / actual:** what should happen, what did
- **Regression check:** test or command that would fail before the fix
- **Confidence:** high | medium | low
```

List untested core journeys and the next useful validation. Do not ask for a decision when none is needed.
