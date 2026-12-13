# Product brief and delivery handoff

Fill in the sections the request needs. One Markdown document by default; if split, keep one requirements table and link to it.

## Rules

- Give new IDs only in section 4: `FR-` behaviour, `NFR-` quality, `UX-` experience, and `MET-` or `RISK-` only when a metric or risk is itself a requirement. Keep existing project IDs and never repurpose one. Elsewhere, refer to things by short name.
- **Accepted** requires explicit user intent or an authoritative requirement. Approving a feature does not approve every design choice or threshold.
- Each acceptance example states the initial condition, action, expected result and failure outcome.
- State each policy and open decision once, then refer to it by name.

## 1. Decision summary

Title, date, scope, sources, owner if known, proposed or accepted:
User problem, proposed experience, value:
First-release boundary, main uncertainty, next step:

## 2. Opportunity and evidence

Users and context (buyer and payer if different):
Outcomes, current alternatives, how often and how badly it hurts, what is different:
Concepts considered, choice, tradeoffs, evidence against:

| Assumption | Source and confidence | If wrong | Validation |
| --- | --- | --- | --- |

## 3. Experience and scope

Journeys (trigger, action, result, permission, error, recovery):
Screens, hierarchy, key wording, accessibility, devices and languages, consent, notifications:
Domain rules and policies:
Included now, deferred, not doing, hard constraints, preferences:
Designs (link real ones; label text proposals):

## 4. Authoritative requirements

| ID | Observable requirement | Source | Decision status | Priority/slice | Acceptance example | Dependencies |
| --- | --- | --- | --- | --- | --- | --- |

Decision status is **accepted**, **proposed**, **assumed**, **deferred** or **unknown**; track verification (verified, partial, unverified, not applicable) separately, from evidence. Quality targets need units and conditions (percentile, workload, environment or time bound); leave missing thresholds unknown. Security, privacy, accessibility, operability and compatibility requirements belong in this table.

## 5. Business, metrics and experiments

Adoption, activation, retention, revenue or internal value (label pricing scenarios):

| Metric | Formula, cohort, window | Baseline and target status | Source and guardrail | Decision it informs |
| --- | --- | --- | --- | --- |

| Experiment | Hypothesis and method | Audience and signal | Threshold and effort | Next step if negative or positive |
| --- | --- | --- | --- | --- |

## 6. Architect handoff

Actors and roles, system boundary, journeys and invariants (by requirement ID):
Data, ownership, sensitivity, lifecycle, integrations:
Hard and preferred constraints (quality, technology, team):
Feasibility questions, spikes, decisions left to architecture:
Ready, ready with assumptions, or blocked (which decision, and why):

## 7. Engineer and QA handoff

For each slice, ordered by value, risk and dependency:

Outcome and requirement IDs:
Acceptance and boundary examples, role rules, failure and recovery states:
Design links, synthetic data, open questions:
Proposed checks (functional, integration, UX, accessibility, security, performance, resilience):
Prototype-ready, implementation-ready or blocked:

Do not invent dates, estimates, APIs, repository paths or contracts.

## 8. Launch, learning and open decisions

First cohort, onboarding and support, metrics, harm guardrails, feedback, evidence needed to expand:
Owners and triggers for maintenance, learning, retirement, export and deletion (unknown stays unassigned):

| Open decision | Affected IDs | Current assumption | Impact | Next action and decide by |
| --- | --- | --- | --- | --- |

On an update, list what changed and which journeys, metrics, design, code, tests and release plans it affects.
