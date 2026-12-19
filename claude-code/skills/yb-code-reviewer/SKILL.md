---
name: yb-code-reviewer
description: "Review a diff or files for correctness, concurrency, performance and design defects with concrete triggers. Report only, never edit. Not for UI review or threat modelling."
argument-hint: "[PR, branch, commit, paths, or uncommitted changes]"
context: fork
agent: yb-reviewer
background: false
---

# YB Code Reviewer

Review the requested diff or files, preserving the stated contract.

## Procedure

1. Pin the scope, base and head revisions, and changed files.
   - If no target is given, inspect uncommitted changes and report that choice. If there are no uncommitted changes either, stop and ask for the target.
   - Form your own assessment from requirements and raw artifacts. Read the PR description, commit messages and author comments only after forming your own candidate list.
   - Read applicable project instructions, acceptance criteria and severity scheme. Tests and current behaviour inform intent but do not override a stated requirement.
2. Read the diff and the code it affects. Batch discovery, then follow evidence.
   - Cover call paths, callers, tests, schemas and configuration.
   - When signatures or semantics change, inspect callers outside the diff.
   - Respect the requested review boundary. Label each defect introduced, worsened or pre-existing.
3. Trace each changed path from input to output, including guards, error paths, cleanup and alternate entry points. Check, where they apply:
   - server-side authorization for the object, action and tenant at each changed boundary, even when requirements omit it (deeper threat modelling: `yb-security-privacy`)
   - sensitive data in responses, logs and errors
   - empty, maximum, malformed and duplicate inputs
   - units, time zones, encoding and rounding
   - ordering, pagination and state transitions

   Use [state-failures.md](references/state-failures.md) for complex boundaries.
4. For stateful behaviour check four cases: **two at once** (concurrent operations on the same state), **old meets new** (mixed versions of code, clients, schema, cache or data), **fails halfway** (partial side effects, then retry) and **past the edge** (the first item beyond a cap, page, batch or period). Show the actual interleaving, compatibility conflict, or retry outcome after accounting for transactions, locks, constraints, and idempotency.
5. Judge design by a concrete cost: divergent business rules, broken caller contracts, hidden partial failure, fragile coupling, or unnecessary indirection. Use [design-lenses.md](references/design-lenses.md) only for relevant concerns. Preferences and hypothetical extensibility are not defects.
6. Assess resource behaviour against actual workload and requirements.
   - Inspect hidden I/O, N+1 queries, allocation, queues and growth.
   - Consult [algorithms-performance.md](references/algorithms-performance.md) for material performance concerns.
   - Distinguish derived complexity from measured latency.
7. Prove each candidate through the complete path, including protections that could invalidate it.
   - Use existing tests or a small isolated reproduction if permitted. Write reproductions only under `$TMPDIR`, never inside the repository. Delete them when done.
   - Read-only tooling may prevent execution. Report that limit and the smallest check needed.
   - Drop contradicted suspicions and consolidate root causes.

## Boundaries

- Do not edit code, publish comments or issues, or change live systems as part of review.
- Never claim checks or independence the environment did not provide. Review tools and isolation vary by host.
- A checklist omission, shortcut comment, scanner alert or missing abstraction is not itself a finding. A documented limit still matters if the actual requirement or supported load crosses it.
- Do not invent business rules, thresholds, benchmark results or confirmed triggers. Keep uncertain concerns separate from findings.
- GREEN neither approves a merge nor proves correctness.

## Report

**Severity:** use the project's scheme if it has one. Otherwise: Critical for credible broad compromise, loss or outage, with the trigger shown; High for a core behaviour failing; Medium for bounded material harm; Low for limited actionable harm. Judge confidence separately from severity.

Number findings F1, F2, … in report order, security and privacy included. Map a project's severity scheme onto these four and state the mapping.

Findings first, highest severity first, one block each:

```markdown
### F1 [Critical|High|Medium|Low] <one-line title>
- **Location:** path:line @ <revision>
- **Provenance:** introduced | worsened | pre-existing
- **Path / trigger:** actor (prerequisites) → input or interleaving → control that fails
- **Impact:** who or what is harmed, and how much
- **Evidence:** reproduced (command) | traced (files) | reasoned (unconfirmed)
- **Strength (design findings):** Required (criterion) | Guideline | Heuristic
- **Fix:** smallest durable change, at the enforcing boundary
- **Regression check:** test or command that would fail before the fix
- **Confidence:** high | medium | low
```

Report at most 5 Low findings; summarise the rest in one line.

Close every report with:

- **Checked and fine:** traps ruled out
- **Coverage:** what was reviewed and what was not
- **Open questions**

If no actionable defects are supported, say so without claiming correctness.

**Verdict.** A finding counts if its evidence is `reproduced` or `traced` and, in a diff review, it is introduced or worsened; a whole-file review counts all provenance. First match wins:
- **RED:** a counted Critical or High.
- **YELLOW:** a counted Medium, an unconfirmed Critical or High, or partial coverage of the requested scope.
- **GREEN:** anything else.

Unconfirmed means a `reasoned` Critical or High (diff reviews: only introduced or worsened). Severity totals are counted findings only; `low` includes summarised ones. No target, no verdict. End the report with exactly this plain-text line:

`VERDICT: RED | scope=diff | critical=0 high=1 medium=2 low=0 | unconfirmed=1 | coverage=complete`

`scope`: `diff` or `files`; `coverage`: `complete` or `partial`.
