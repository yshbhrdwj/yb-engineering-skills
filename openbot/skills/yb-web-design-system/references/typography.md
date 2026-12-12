# Typography

Decide type from content and context: what is read, how long, at what distance and density, in which languages.

## Families and identity

Choose a family for its job, then its voice. Text faces need open apertures, a generous x-height, distinct `Il1` and `0O`, and multiple weights. One family with a good weight range is often stronger than a pairing; pair only when roles differ clearly, and match x-height and mood. Distinctiveness comes more from size, weight, case, and spacing than from an exotic font.

## System versus web fonts, and loading

A system stack costs nothing to load and suits dense applications and tools. Web fonts buy identity at a cost: budget usually one variable file per family, subset to the needed scripts, self-hosted where the stack supports it, with `font-display` chosen deliberately (`swap` shows fallback text immediately; `optional` avoids late swaps). Reduce swap shift with `size-adjust`, `ascent-override`, and `descent-override` in the fallback `@font-face` (some framework font tools do this; see frameworks-feasibility).

## Variable fonts and optical sizing

A variable font permits intermediate weights (for example 350–380 for body text on dark backgrounds, where light text looks bolder). Keep `font-optical-sizing: auto` for families with an `opsz` axis unless an effect needs otherwise.

## Scales

Start from a modular ratio, then adjust steps to roles: 1.125–1.2 for dense applications, 1.25–1.333 and up for editorial and marketing pages. Name steps by role (`display`, `heading-1`, `body`, `caption`, `label`), not by pixel.

Fluid type: `font-size: clamp(2rem, 1.2rem + 2.5vw, 3.5rem)`. Always include a `rem` term; a pure `vw` value ignores zoom. Keep body text fixed or nearly fixed (about 1rem to 1.125rem). Application UI rarely needs fluid type.

## Roles

- Body: about 16–18px equivalent for reading; dense application UI may use 14px for secondary data, rarely smaller for anything users must read.
- Headings: separate levels by size or weight, not color alone. Heading levels follow document structure, not visual size.
- Labels and captions: smaller, often medium weight; uppercase only for short labels, with tracking about 0.04–0.08em.
- Numerals: `font-variant-numeric: tabular-nums` wherever numbers are compared in columns, update live, or align (tables, prices, timers, tickers); proportional numerals jitter.

## Measure, leading, tracking

Body measure 45–75 characters (`max-width: 65ch` for prose). Leading about 1.4–1.6 for body, 1.05–1.25 for large display. Large display type wants slightly negative tracking (about −0.01 to −0.03em), body none, small text and uppercase positive.

## Truncation and balancing

Truncate only text whose full value is available elsewhere; prefer wrapping for anything users must read or compare. `text-wrap: balance` evens short headline blocks; `text-wrap: pretty` reduces orphans in body copy. Never clamp content users must act on.

## International text and RTL

Plan for 30–40% text expansion (more for short labels). CJK needs larger sizes or more leading and no letter-spacing; Arabic and Devanagari need taller line boxes. Use logical properties so layouts mirror in RTL; mirror directional icons, never logos, media controls, or numbers. Fallback stacks must cover every supported script.

## User scaling

Size type in `rem`; never set a root font size in `px` that overrides the user's default. Zoom, resize, and text-spacing requirements are in [accessibility-design](accessibility-design.md#reflow-zoom-and-text-spacing).

## Judging rendered type

Check real content at real sizes: baselines across a row, icon-to-text alignment, orphaned words in headings, bold text that looks heavy in dark mode, button labels that sit high, numbers that jitter. Without rendering, list these as hypotheses to verify.
