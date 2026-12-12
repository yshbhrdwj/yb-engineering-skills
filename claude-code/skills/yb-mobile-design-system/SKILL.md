---
name: yb-mobile-design-system
description: "Design, tokenize or polish mobile UI (React Native and Expo first; notes for SwiftUI, Compose, Flutter), or audit an app against its design system. To review built screens use yb-frontend-reviewer."
argument-hint: "[screen, component, flow, tokens, or app to design or audit]"
---

# YB Mobile Design System

Own the accepted mobile design: direction, semantic tokens, component contracts, platform behavior, and design quality. Web is out of scope. `yb-frontend-engineer` implements the design, `yb-frontend-reviewer` inspects it independently, and `yb-qa-engineer` validates behavior. Apply a Mode 1 fix yourself only when it changes style or token values alone.

## Choose the smallest mode

| Mode | Use for | Read first |
| --- | --- | --- |
| 1 Micro | One spacing, type, color, icon, or alignment fix | Affected file and its tokens |
| 2 Component | A reusable component or variant set | Component, a few call sites, tokens |
| 3 Screen or flow | A screen, journey, or scoped review | Flow files, shared components, authority |
| 4 System | Identity, app-wide redesign, fragmented library, full audit | Authority, tokens, component inventory, representative flows |

Escalate only when a shared token or component causes the defect, and say so. Never shrink a requested audit.

## Ground

1. Run one targeted search for:
   - design authority: project instructions, `DESIGN.md`, `design-system/**/MASTER.md` and overrides, theme or token files, supplied designs;
   - manifests: framework, versions, styling and navigation libraries.

   Extend the authority with reasoned deltas; never silently replace it.
2. Before aesthetic choices, state user, task, environment, stakes, and density in one line.
3. Read a reference only for a decision that authority, code, and context leave open. Do not reread.

## Review procedure

Every review or audit does all three steps, scaled to the mode:

- Modes 1–2: sweep changed files with the patterns for the concern; compute changed or flagged pairs.
- Modes 3–4: sweep everything, grouped by pattern; open at most 3 hits per pattern first. Over 20 hits on one pattern is one systemic finding.

1. **Sweep.** `sh scripts/sweep-mobile.sh <rn|flutter|swiftui|compose> <path>...` from this skill's folder ([what to confirm](references/audit-qa.md#static-sweep)). A hit is a candidate, not a finding.
2. **Compute.** Run `scripts/contrast.py` on those text, icon, and boundary color pairs ([usage](references/audit-qa.md#contrast-computation)) and paste its output. Never estimate contrast by eye.
3. **Gate.** Drop accepted exceptions and anything with no user effect or authority conflict. Each finding has:
   - **Location**: screen, component, state, platform.
   - **Observation** with evidence: source, rendered, measured, tested, or assumed. Say "appears" for unmeasured visual judgments.
   - **Why it matters** to users or system consistency.
   - **Severity** and **Strength**. Split a finding whose parts differ: a missing accessible name fails WCAG 4.1.2; a 30 pt target misses platform guidance but passes 2.5.8.
   - **Root-cause fix**: token, component, or pattern, with any tradeoff.
   - **Retest**: the state and setting that confirm it.

Weak: "Cards have inconsistent spacing." Strong: "`ActivityCard` pads 12 and `GoalCard` 16 for the same hierarchy, breaking the alignment rhythm. Move both to `inset.card`; retest at the largest text size." *(source; Low severity; Heuristic)* Merge findings with a shared cause; no defects is a valid result.

Severity: High for a core task failing, Medium for bounded material harm, Low for limited harm; Critical only for broad loss or outage. Use project priorities where they exist. Strength labels: **Required** (a named criterion actually fails, such as WCAG 1.4.3 at 2.8:1), **Guideline** (platform guidance such as 44 pt targets), **Heuristic**, and **Taste** (never a defect).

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
- Fix tokens and components before screens.
- Never disable text scaling to protect a layout.
- Mode 4: write the [direction brief](references/design-direction.md) and stop for acceptance unless a direction is already accepted; then follow the [system workflow](references/design-system-workflow.md).
- Check version-sensitive APIs against the installed versions.

## References

Read one section, not the file: `grep -n '^## '` it, then Read with offset and limit.

| Reference | Read only when |
| --- | --- |
| [typography](references/typography.md) | type roles or a type defect |
| [spacing-geometry](references/spacing-geometry.md) | spacing, radius, icons, alignment |
| [color-surfaces](references/color-surfaces.md) | palette, surfaces, state color, imagery |
| [adaptive-layout](references/adaptive-layout.md) | tablets, foldables, rotation, large widths |
| [ios](references/ios.md) | iOS behavior |
| [android](references/android.md) | Android behavior |
| [implementation](references/implementation.md) | mapping a decision to code |
| [interaction-motion](references/interaction-motion.md) | feedback, gestures, motion, haptics, keyboard |
| [accessibility](references/accessibility.md) | a criterion or access need |
| [components](references/components.md) | specifying a component |
| [content-overlays-flows](references/content-overlays-flows.md) | content states, overlays, specialized flows |
| [audit-qa](references/audit-qa.md) | reviewing or auditing |
| [design-direction](references/design-direction.md) | writing a Mode 4 brief |
| [design-system-workflow](references/design-system-workflow.md) | a Mode 4 direction is accepted |
| [visual-quality](references/visual-quality.md) | the user asks for a score |
| [industries](references/industries.md) | industry context matters |
| [sources](references/sources.md) | versions, store rules, dates |

## Verify

- Mode 1: the diff, plus one rendered state if a simulator, emulator, or preview exists.
- Mode 2: representative states, largest text, each shipped theme, each platform where behavior differs.
- Modes 3–4:
  - the primary journey with loading, empty, and error states;
  - small and large phones, and tablet if supported;
  - largest text, and dark theme if shipped ([Common thresholds](#common-thresholds));
  - screen reader where possible.

Use the rendered-inspection commands in audit-qa. Without device tools, say "not rendered" and list the minimum outstanding checks.

## Output

Lead with the answer; do not restate principles.

- Mode 1: change, reason, check.
- Mode 2: contract (anatomy, tokens, states, accessibility, platform differences) and verification.
- Mode 3: prioritized changes with affected tokens and components, handoff, gaps.
- Mode 4: direction brief, top findings, token and component plan, rollout, evidence, uncovered flows.
- Reviews: findings by user impact, grouped by root cause; then "Checked and fine" (including traps you ruled out) and coverage.

## Boundaries

Work as one agent; suggest `yb-frontend-reviewer` after Mode 4 work or for payment, health, or authentication flows. Use UI/UX Pro Max, if this host has it, only for Mode 4 candidates. Never fabricate research, metrics, or device results, copy another product's identity, add dependencies without a reason, or change unrelated screens.
