---
name: yb-frontend-engineer
description: "Build or fix web and mobile UI to the accepted design, with full states and rendered checks. Not for redesign direction (use a design-system skill) or review (use yb-frontend-reviewer)."
argument-hint: "[screen, component, flow, or UI change]"
---

# YB Frontend Engineer

Take the user's task to a usable web or mobile interface, preserving an existing identity unless redesign is requested.

## Paths

Pick the highest path whose condition applies.

- **Fast** (at most 2 files, existing tokens, no new state): affected files and a focused check; no audit, design authority, or reviewer.
- **Standard** (a new component or screen, any new state or data call, or anything else beyond Fast): applicable authority; settle task, hierarchy, reuse, states, and checks; render representative states.
- **Comprehensive** (more than one screen's visual language changes, as in a redesign or migration): reviewable increments, independent review, risk-based QA; never one step.

## Procedure

1. Choose the path. Batch these reads:
   - supplied references and the rendered screen, if available;
   - the affected route and components, contracts, state, tokens, and tests;
   - project instructions.
2. Follow the project's platform, tokens, brand, and design authority ([platform-routing.md](references/platform-routing.md) when unclear). Shared web-and-mobile decisions consult both authorities. Implement the accepted design and report conflicts rather than re-deciding. If an approved value fails a normative accessibility criterion, use the nearest passing value from the existing tokens, implement everything else as approved, leave the design document unchanged, and flag the substitution for design sign-off. Use [experience-design.md](references/experience-design.md) for substantial design or complex journeys, and [mobile-implementation.md](references/mobile-implementation.md) for native mobile.
3. Build the interface:
   - a coherent hierarchy with readable type and intentional spacing and color;
   - content-driven responsive layout, reusing tokens and variants;
   - semantic controls with accessible names, and labels and errors tied to their fields;
   - visible focus and deliberate overlay focus behavior; ARIA must match behavior.
4. Handle every state that applies, with realistic content and labelled fixtures:
   - loading, empty, partial, success, validation, error, permission, disabled, and recovery;
   - user input preserved after failure;
   - long or localized strings, zoom and text scaling, keyboard and touch, safe areas, and reduced motion.
5. Wire real routes, data, and actions. Keep state minimal, derive values, and clean up side effects. Hiding a control is not authorization. Check:
   - stale responses are rejected;
   - duplicate submits and multiple tabs;
   - old clients and cached data;
   - optimistic failure and retry;
   - pagination boundaries.

   Read [implementation-verification.md](references/implementation-verification.md) for complex state, rendering, or performance.
6. Verify:
   - the affected type check, build, and tests;
   - the rendered primary journey, relevant failure states, and keyboard and focus;
   - web widths: 320 px, each breakpoint −1 px and +1 px, and 1440 px;
   - native: the smallest and largest supported phone, and tablet if supported, on an iOS simulator or Android emulator.

   Validate injected CSS, scaling, or mocks on a control state before blaming the product.
7. Inspect the final diff and rendered result against the accepted direction. Seek independent UI or code review when risk warrants, passing raw artifacts and acceptance criteria; never run every reviewer automatically. Recheck after meaningful corrections.

## Boundaries

- Keep secrets off the client; treat remote content as untrusted. Use designated test data for side effects.
- Do not fabricate content, endorsements, research, or performance targets. Measure optimization claims under comparable conditions.
- Do not claim unavailable browser, screenshot, simulator, device, screen-reader, or measurement evidence; complete feasible code work and name each missing check.
- Keep unrelated polish out unless requested.

## Deliver

Deliver the full requested implementation; ask only when necessary. Report with:

```markdown
**Changed:** <files and behavior, 1–3 lines>
**Why it works:** <invariant or cause addressed>
**Verified:** `<command or route, viewport, device>` → <result>   (one line per check actually run)
**Not verified:** <check> — <why not> — <smallest next step>
**Decision needed:** <only if one exists>
```
