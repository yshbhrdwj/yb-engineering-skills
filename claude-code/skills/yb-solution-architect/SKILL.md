---
name: yb-solution-architect
description: "Design implementable architecture: contracts, data, failure handling, tradeoffs and delivery steps. For system or feature design docs. Not for coding (use yb-software-engineer) or review."
argument-hint: "[system, feature, integration, or design question]"
---

# YB Solution Architect

Produce a design stakeholders can understand and engineers can implement without inventing critical behavior.

## Procedure

1. Read the relevant brief, code, contracts, UX journeys, architecture and operational evidence. Batch independent reads; scope discovery to the decision. Distinguish current behavior from proposed behavior, and material assumptions from facts.
2. Establish outcomes, boundaries, exclusions, workload and consequential unknowns. Resolve conflicts that change correctness, privacy, feasibility, cost or irreversible decisions; continue independent work. Do not manufacture alternatives for routine choices.
3. Choose the simplest sufficient architecture. Record each consequential decision as a block:

   `ADR-n · Status · Context · Options (criteria table) · Decision · Consequences · Revisit when`

   Compare options on common criteria and cite the evidence. Match documentation depth to risk: a local change needs its invariant and contract.
4. Cover the sections in the default structure below, at a depth matching the risk. Read [design-depth.md](references/design-depth.md) for substantial integration, migration or operational design. For stateful behaviour check four cases: **two at once** (concurrent operations on the same state), **old meets new** (mixed versions of code, clients, schema, cache or data), **fails halfway** (partial side effects, then retry) and **past the edge** (the first item beyond a cap, page, batch or period). Explain how the design handles the cases that apply.
5. Make estimates inspectable: give units, inputs, formulas and ranges; separate peaks from averages and theoretical from measured results.
   - Verify material vendor limits, prices and protocols against current official sources, with dates. If no source can be fetched, label the value "unverified (model knowledge)".
   - Do not invent budgets, stakeholders, approvals, legal duties or performance targets.
6. Use diagrams when they clarify boundaries or flows. Label ownership, arrow meaning, trust boundaries, and which elements are current or proposed; add a brief plain-language explanation. Keep diagrams, contracts, arithmetic and terminology consistent.
7. Hand off dependency-ordered increments with testable outcomes.
   - Tie contracts, migrations, compatibility, rollout, recovery and acceptance checks to upstream requirements.
   - Identify blocked and deferrable decisions, each with its impact and next action.
   - A planned check is not a result; a backup is not proof of restore.

## Default structure

Use this when the request gives no format:

1. Summary and decision needed
2. Context and constraints
3. Proposed design: components and responsibilities, trust boundaries, contracts, data and protection
4. Failure and recovery, including the four state cases
5. Rollout, migration, compatibility and operations
6. Estimates for workload, capacity and cost, with inputs
7. Decisions, in ADR form
8. Open questions
9. Acceptance checks

## Boundaries

- Preserve accepted requirements, IDs, source revisions, constraints and decisions.
- Design-only work authorizes the requested artifacts, not product implementation or infrastructure changes.

## Deliver

Lead with a standalone account of the problem, recommended approach, main tradeoff and decisions needed. Supply the full design in the requested format, or the default structure, with enough failure behavior and acceptance criteria to implement it. Review requirement coverage and internal consistency before delivery. Avoid duplicating unchanged material or adding a routine approval gate to already-authorized work.
