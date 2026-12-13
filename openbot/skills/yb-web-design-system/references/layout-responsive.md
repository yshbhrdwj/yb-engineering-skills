# Layout, spacing, and responsive behavior

Responsive design re-expresses the same priority under different space and input: adapt, do not scale.

## Grid and flex

Use grid for page structure and aligned collections, flexbox for one-dimensional rows. Applications are usually better served by named regions with explicit tracks than a 12-column grid. `repeat(auto-fill, minmax(min(100%, 18rem), 1fr))` reflows a collection without breakpoints or overflow. Give flex and grid children `min-width: 0` where text must truncate or wrap.

## Containers and gutters

Set content widths by content, not viewport: prose at the [body measure](typography.md#measure-leading-tracking); forms about 32–40rem; application content can be fluid, with text regions at most `80ch` (Heuristic). Keep a small set of container tokens. Gutters scale gently (`clamp(1rem, 4vw, 2rem)`).

## Spacing and density

Separate three tiers: inside components, between related components, between page sections. Marketing pages space generously to pace a story; applications compress. Offer density as tokens (row height, control height, cell padding), not per-screen overrides: data rows about 32px compact, 44–48px comfortable.

## Alignment

Align text baselines, the left edge of text (not of icons or borders), and optical centers. Numbers align right so magnitudes compare. Fix misalignment in the shared component or token, not with one-off pixel offsets.

## Breakpoints

Set breakpoints where the content breaks, not at device widths, in `rem` or `em` so they move with text zoom. Check intermediate widths, where most layout defects live. Use container queries (`container-type: inline-size`, `@container (min-width: 30rem)`) for reusable components; keep viewport queries for page structure.

## What changes, and when

- Reflow before you hide: stack columns, wrap toolbars, move secondary panels below primary content.
- Change navigation when its items no longer fit at a readable size; collapsing below a device width that still has room is a defect.
- Collapse support content (filters, metadata, secondary actions) into disclosures, never the primary task.
- Ultra-wide screens need a maximum content width or a useful extra region, not stretched lines.
- Keep the primary action reachable: sticky only when the page is long and the action is the goal.
- Coarse pointers need larger targets (`@media (pointer: coarse)`); do not infer touch from width.

## Sticky, fixed, and nested scrolling

Sticky elements cost reading space, more so under zoom: cap them or let them scroll away at small heights (`@media (max-height: …)`). Set `scroll-padding-top` to the sticky header height so focused content is not hidden. Avoid nested scroll containers in one axis; where unavoidable, make the inner region visibly bounded, focusable, and labelled. Use `overscroll-behavior: contain` on overlays.

## Viewport units and browser chrome

`100vh` on mobile includes the area behind collapsing toolbars. Use `svh` to fit the smallest viewport, `dvh` to track the toolbar (it resizes during scroll), or `min-height`. Respect `env(safe-area-inset-*)` in webviews and installed apps; webviews may lack hover and limit `position: fixed`. On landscape phones avoid tall fixed headers and full-height sections.

## Layout stability

Reserve space for everything that loads later (`width`/`height` or `aspect-ratio`, fixed ad slots, metric-matched fallback fonts, same-size skeletons). Never insert content above what the user is reading unless they asked.
