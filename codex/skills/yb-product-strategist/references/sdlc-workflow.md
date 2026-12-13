# SDLC routing and handoffs

Use for end-to-end coordination. Route to the smallest useful set of specialists; the lifecycle is iterative, not a mandatory ceremony.

## Shared contract

Carry artifact version/source, outcome/scope, stable requirement IDs, accepted/proposed decisions, actual evidence, unresolved assumptions, dependencies, and next role. Preserve project IDs or `FR-`, `NFR-`, `UX-`, `MET-`, `RISK-`; architecture adds `ADR-`. Link requirements to design, implementation, tests, and release evidence rather than duplicating stale tables.

**Accepted decision**, **implemented behavior**, **verified behavior**, and **authorized release** are separate states. Readiness reports evidence, not a new permission requirement. User scope and host permissions still govern execution.

| Stage | Skill | Principal handoff |
| --- | --- | --- |
| Discover, validate, define UX/scope | `yb-product-strategist` | Idea/evidence → product brief, journeys, requirements, metrics, assumptions |
| System design | `yb-solution-architect` | Brief/current system → contracts, data/failure model, decisions, delivery increments |
| Web design system | `yb-web-design-system` | Accepted goals and current UI → web direction, tokens, component contracts, design document |
| Mobile design system | `yb-mobile-design-system` | Product intent and current app → direction, tokens, component contracts, acceptance checks |
| Implement | `yb-software-engineer` | Requirements/design → working slices, migrations, tests, actual checks |
| Build frontend | `yb-frontend-engineer` | Journeys, accepted design and contracts → interactive UI built to the accepted design, with responsive and accessibility evidence |
| Review frontend | `yb-frontend-reviewer` | Rendered UI/code/criteria → grounded UX, visual, accessibility, interaction findings |
| Verify quality | `yb-qa-engineer` | Requirements/build/risks → test evidence, defects, UX/NFR coverage, residual gaps |
| Review code | `yb-code-reviewer` | Diff/contracts/workload → behavior, concurrency, performance, and consequential design findings |
| Land reviewed changes | `yb-merge-pr` | Exact head/reviews/checks → authorized merge or precise blocker |
| Assess trust/data risks | `yb-security-privacy` | Relevant lifecycle artifacts → threat/privacy findings and remediation evidence |
| Release and operate | `yb-release-operator` | Candidate/evidence → rollout/recovery, executed checks if authorized, operational record |
| Live incident | `yb-incident-responder` | Symptom and evidence → cause or open hypotheses, authorized mitigation, postmortem |
| Learn, maintain, retire | Product + operations + affected specialists | Outcomes/incidents/cost → revised brief, maintenance, deprecation/export/deletion plan |

Check skill availability; missing specialists remain explicit gaps, with bounded fallback work assigned by competence. No hard dependencies or automatic orchestration are implied.

## Apply proportionately

- Small fixes may start at diagnosis/testing; new products benefit from discovery/design. Incidents start with `yb-incident-responder` and authorized containment, not a product workshop.
- Security, privacy, accessibility, and operability start early. Product acceptance, code review, and test execution serve different purposes.
- Independent reviewers form initial findings from raw artifacts, then reconcile duplicate causes and conflicting evidence. Delegate only when useful.
- Contradictory requirements return to product/architecture. Implementation convenience does not authorize dropping accepted behavior.
- Release planning does not authorize deployment, external messages, or destructive data changes. Do not create unrequested monitors.
- Feed real usage, support, incidents, reliability, and cost back to product decisions. Explicitly assign monitoring, recovery, support, and retirement owners; unknown ownership is a gap.

Frontend specialization preserves product intent and architecture boundaries. Use the frontend engineer for surface design and implementation; the frontend reviewer independently checks experience and interaction evidence. QA consolidates acceptance coverage. Reuse checks and deduplicate root causes instead of running every reviewer automatically.
