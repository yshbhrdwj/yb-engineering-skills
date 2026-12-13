---
name: yb-mobile-design-system
description: "Native mobile design authority (iOS, Android, React Native/Expo, Flutter): direction, tokens, component specs, platform UX, and visual audits. Use for mobile UI design, polish, redesign, or review."
argument-hint: "[screen, component, flow, tokens, or app to design or audit]"
---

# YB Mobile Design System

Own the accepted mobile design: direction, semantic tokens, component contracts, platform behavior, and design-quality judgment. Web interfaces are out of scope. `yb-frontend-engineer` implements the accepted design, `yb-frontend-reviewer` inspects it independently, and `yb-qa-engineer` validates behavior and regressions. Apply a requested Mode 1 fix yourself only when it changes style or token values alone.

## Choose the smallest mode

| Mode | Use for | Read first |
| --- | --- | --- |
| 1 Micro | One spacing, type, color, icon, or alignment fix | Affected file and its tokens |
| 2 Component | A reusable component or variant set | Component, a few call sites, tokens |
| 3 Screen/flow | A screen, journey, or scoped review | Flow files, shared components, authority |
| 4 System | Identity, app-wide redesign, fragmented library, full audit | Authority, tokens, component inventory, representative flows |

Escalate only when a shared token or component causes the defect, and say so. Never shrink a requested audit.

## Ground

1. Run one targeted search for design authority (project instructions, `DESIGN.md`, `design-system/**/MASTER.md` and overrides, theme or token files, supplied designs) and manifests (framework, versions, styling and navigation libraries). Extend authority with reasoned deltas; never silently replace it.
2. Before aesthetic choices, state the product context in one line: user, task, environment, stakes, density.
3. Read a reference only for a decision that authority, code, and context leave open. Do not reread what is in context.

## Review procedure

For every review or audit, do all three steps, scaled to the mode. Modes 1–2: sweep only the changed files, with only the patterns for the concern, and compute only changed or flagged pairs. Modes 3–4: full sweep, grouped by pattern; open at most 3 hits per pattern first. More than 20 hits on one pattern is one systemic token or component finding, not 20.

1. **Sweep.** Run `sh scripts/sweep-mobile.sh <rn|flutter|swiftui|compose> <path>...` (in this skill's folder; [what to confirm](references/audit-qa.md#static-sweep)) before judging files one by one. A hit is a candidate, not a finding.
2. **Compute.** Run `scripts/contrast.py` (same folder; [usage](references/audit-qa.md#contrast-computation)) on those text, icon, and boundary color pairs and paste its output. Never estimate contrast by eye.
3. **Gate.** Check the authority's accepted exceptions and drop anything without a user effect or authority conflict. Each finding has:
   - **Location**: screen, component, state, platform.
   - **Observation** and evidence: source, rendered, measured, tested, or assumed. Say "appears" for unmeasured visual judgments.
   - **Why it matters**: user effect or system consistency.
   - **Strength** (below). Split a finding whose parts differ: a missing accessible name fails WCAG 4.1.2; a 30 pt target misses platform guidance but passes 2.5.8.
   - **Root-cause fix**: the token, component, or pattern to change, with any tradeoff.
   - **Retest**: the state and setting that confirms it.

Weak: "Cards have inconsistent spacing." Strong: "`ActivityCard` pads 12 and `GoalCard` 16 for the same hierarchy, breaking the alignment rhythm. Move both to `inset.card`; retest at the largest text size." *(source; Heuristic)* Merge findings with a shared cause; no defects is a valid result.

Strength: **Required** only when a named criterion is actually failed (WCAG 1.4.3 at 2.8:1). Platform guidance such as 44 pt targets is **Guideline**. Then **Heuristic**. **Taste** is never a defect.

## Common thresholds

Apply these labels wherever a threshold is mentioned. "Required" means where WCAG applies.

| Item | Rule | Strength |
| --- | --- | --- |
| Text contrast | 4.5:1; large text 3:1 | Required (1.4.3) |
| Non-text contrast | 3:1 for boundaries, icons, focus and state indicators | Required (1.4.11) |
| Target size | 24 × 24 pt/dp, or the spacing exception | Required (2.5.8) |
| Target size | 44 × 44 pt (iOS), 48 × 48 dp (Android) | Guideline |
| Auto-moving content over 5 s beside other content | Can be paused, stopped, or hidden, unless essential | Required (2.2.2, A) |
| Reduce Motion setting | Honored | Guideline |
| Dark appearance | Supported | Guideline; Required only if the design authority demands it |

Large text: at least 24 pt/dp regular or at least 18.66 pt/dp bold. WCAG's 18 pt and 14 pt are CSS points; for apps, [WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/) replaces CSS px with density-independent units (iOS pt, Android dp).

## Design

- Tie each choice to task completion, comprehension, accessibility, trust, or intended emotion.
- Share tokens and identity; keep native navigation, back, sheets, pickers, and haptics unless the product states a reason.
- Fix root causes in tokens and components before screens.
- Treat accessibility as a constraint; never disable text scaling to protect a layout.
- Mode 4: write the direction brief from [design-direction](references/design-direction.md) and stop for acceptance unless a direction is already accepted; then follow [design-system-workflow](references/design-system-workflow.md).
- Check version-sensitive APIs against the installed versions.

## References

Read one section, not the file: `grep -n '^## '` it, then Read with offset and limit.

| Reference | Read only when |
| --- | --- |
| [typography](references/typography.md) | setting type roles or fixing a type defect |
| [spacing-geometry](references/spacing-geometry.md) | deciding spacing, radius, icons, or alignment |
| [color-surfaces](references/color-surfaces.md) | deciding palette, surfaces, state color, or imagery |
| [adaptive-layout](references/adaptive-layout.md) | the screen must work on tablets, foldables, rotation, or large widths |
| [ios](references/ios.md) | deciding iOS behavior: the section for that concern |
| [android](references/android.md) | deciding Android behavior: the section for that concern |
| [implementation](references/implementation.md) | mapping a decision to code: your stack's section |
| [interaction-motion](references/interaction-motion.md) | deciding feedback, gestures, motion, haptics, or keyboard behavior |
| [accessibility](references/accessibility.md) | checking a criterion (Requirement map) or one access need |
| [components](references/components.md) | specifying a component: its family section |
| [content-overlays-flows](references/content-overlays-flows.md) | designing content states, overlays, or a specialized flow |
| [audit-qa](references/audit-qa.md) | reviewing or auditing: Static sweep and Rendered inspection |
| [design-direction](references/design-direction.md) | writing a Mode 4 direction brief |
| [design-system-workflow](references/design-system-workflow.md) | a Mode 4 direction is accepted |
| [visual-quality](references/visual-quality.md) | the user asks for a score |
| [industries](references/industries.md) | product context matters: one industry section |
| [sources](references/sources.md) | an answer depends on a version, store rule, or date |

## Verify

- Mode 1: the diff, plus one rendered state if a simulator, emulator, or preview exists.
- Mode 2: representative states, largest text, each theme the app ships, each platform where behavior differs.
- Modes 3–4: primary journey with loading, empty, and error states; small and large phones; tablet if supported; largest text; dark theme if the app ships one (see [Common thresholds](#common-thresholds)); screen reader where possible.

With device tools, use the rendered-inspection commands in audit-qa. Without them, say "not rendered" and list the minimum outstanding checks.

## Output

Lead with the answer; do not restate principles.

- Mode 1: change, reason, check.
- Mode 2: contract (anatomy, tokens, states, accessibility, platform differences) and verification.
- Mode 3: prioritized changes with affected tokens and components, handoff, gaps.
- Mode 4: direction brief, top findings, token and component plan, rollout, evidence, uncovered flows.
- Reviews: findings by user impact, grouped by root cause; then "Checked and fine" (including traps you ruled out) and coverage.

## Boundaries

Work as one agent; suggest `yb-frontend-reviewer` after Mode 4 work or for payment, health, or authentication flows. Use UI/UX Pro Max, if this host has it, only for Mode 4 candidates. Never fabricate research, metrics, or device results, copy another product's identity, add dependencies without a reason, or change unrelated screens.
