# Design audit and redesign workflow

The audit is a design critique for setting direction. Independent defect review of a built interface belongs to `yb-frontend-reviewer`.

## Audit lenses

Check each:

- Aesthetic quality.
- Functional UX.
- Consistency: count distinct colors, sizes, radii, shadows, spacing and control heights; near-duplicates mean missing tokens or shared components.
- Responsiveness: narrow, intermediate and wide widths, 200% text, coarse pointers.
- Accessibility: requirements apart from recommendations, as in accessibility-design.
- Technical cost.

Run `sh <skill-folder>/scripts/sweep-web.sh <path>...` first; it often finds the root causes: raw hex colors, pixel type sizes, removed outlines, `100vh`, disabled zoom, click handlers on `div` or `span`, `!important` and `role="menu"`. It prints a count and 3 hits per pattern (`--all` shows every hit) and reads one line at a time. A hit is a candidate to confirm. Search by hand for one-off `margin` offsets and fixed widths, and for every pattern without a POSIX shell. Report counts and locations you actually found.

## Findings format

Each material finding states:

- **Severity and strength:** Critical, High, Medium or Low, plus Required (name the criterion), Guideline or Heuristic. Severity is a separate axis: High for a core task failing, Medium for bounded material harm, Low for limited harm; Critical only for broad loss or outage. Use project priorities where they exist.
- **What:** the observed problem in specific terms.
- **Where:** file and line, component, or route and viewport.
- **Why it matters:** the user or business consequence.
- **Evidence:** what was observed and how (rendered at route, viewport, and revision; computed value; code reading). Code-only visual claims are labelled hypotheses.
- **Root cause, if known:** missing token, divergent component, wrong pattern.
- **Correction:** the specific change, at the lowest shared level that fixes it.
- **Verification:** how to confirm the fix.

Separate **defects** (break a requirement, task, or accepted rule) from **suggestions** (optional improvements, with their tradeoff). Do not inflate taste into defects.

Every finding says what to change: not "make it pop" but "reduce the hero heading from 72px to 56px so the CTA enters the first view at 1280×720".

## Redesign phases

1. **Understand.** Take goals and requirements from `yb-product-strategist` artifacts or the user. Identify audience, primary tasks, brand assets that must survive, content, stack, and constraints.
2. **Audit.** Apply the lenses; record what works as well as what fails. What works is preserved by default.
3. **Explore a few directions.** Two or three genuinely different directions only when direction is unresolved; one well-argued direction when the brief already constrains it. Show each on the product's real key screen and recommend one with reasons.
4. **Establish authority.** Once a direction is accepted, define tokens, shared component contracts, and responsive, motion, and accessibility rules. Write them to the project design document (integration-handoffs) and into the stack's token source.
5. **Apply consistently.** Redesign shared components first, then templates, then pages. Page-level overrides need a recorded reason. Never change unrelated behavior: routes, form actions, analytics, data contracts, copy with legal meaning, and URLs stay unless the scope says otherwise.
6. **Validate.** With a browser, check the key routes at representative widths and states, one screenshot per distinct state, naming route, viewport, and revision. Without one, list the visual checks still required. Run `scripts/contrast.py` for new pairs.
7. **Document and persist.** Record accepted decisions, rejected alternatives worth remembering, and open questions in the design document; hand implementation and verification to the other roles.

Greenfield starts at phase 1 with no audit and contracts only the components the first release needs.
