# Color and surfaces

Build a system of roles, not a list of hex values.

## Structure

1. **Ramps.** For each hue (neutral, brand, status), define 10–12 steps in OKLCH: hold hue nearly constant, step lightness evenly, and reduce chroma at the very light and dark ends where sRGB clips. Tint neutrals toward the brand hue (chroma about 0.005–0.02).
2. **Roles.** `bg`, `surface`, `surface-raised`, `surface-sunken`, `border`, `border-strong`, `text`, `text-muted`, `text-on-accent`, `accent`, `accent-hover`, `focus-ring`, and per status (`success`, `warning`, `danger`, `info`) a foreground, subtle background, and border. Charts get their own roles.
3. **Components** use roles only. A raw hex in a component is a defect.

## Neutrals carry the interface

Text uses two or three neutral steps, surfaces a few closely spaced ones. Prefer a very dark neutral to pure black on white. Muted text must still meet its contrast requirement.

## Accent and status

One accent usually suffices: primary action, selection, focus. Decorative use dilutes it. Status colors must differ from each other and from the accent, and pair with icon, text, or position. If the brand accent is red, give destructive actions a distinct non-colour cue (icon, label or position).

## Light and dark modes

Dark mode is a separate palette, not an inversion: dark neutral surfaces (not pure black), lighter surfaces as they rise instead of shadows, desaturated and lightened accents, slightly lighter body weight. Re-check every contrast pair in both modes. Swap role values (CSS variables under `prefers-color-scheme`, a class, or an attribute) so components never change.

## Surfaces, elevation, and borders

Define three to five elevation levels, one job each (page, card, popover, dialog, toast), and separate each by one primary method: lightness step, border, or shadow. Shadows are soft and offset consistently. Prefer spacing to lines. A border that identifies a control's boundary needs 3:1 against adjacent colors; decorative dividers do not.

## Interactive states

Use the state names in the [component contract](components.md#contract-template). Derive hover and pressed by consistent lightness shifts of the same role (or `color-mix()` with the text color). Focus-visible uses a dedicated ring color, offset so it is visible on any fill; see the [focus rules](accessibility-design.md#focus-order-and-visibility). Disabled lowers contrast but stays legible; prefer explaining the reason to disabling silently.

## CSS variables

Declare ramps and roles at `:root`; override roles under the mode selector. Name by role (`--color-danger`), not value. `light-dark()` works where supported; variables under a selector work everywhere.

## Charts and data color

Categorical palettes stay distinguishable with color-vision deficiencies and in grayscale, limited to about six to eight. Sequential scales vary lightness monotonically in one hue; diverging scales meet at a meaningful midpoint. Label lines directly.

## Gradients and transparency

Gradients belong to brand expression; interpolate in OKLCH to avoid muddy midpoints. Text on gradients, images, or translucent glass must meet contrast at its worst point; add a scrim or solid backing when it cannot.

## Contrast methods

Run `python3 <skill-folder>/scripts/contrast.py FG:BG[:text|large|nontext] ...` for each pair and paste its output. It takes hex or `rgb()`/`rgba()`, so pass the sRGB value of an OKLCH token; a translucent background also needs `--bg COLOR`. Requirements are in accessibility-design. Compare against the actual adjacent color, including hover, selected, disabled-with-meaning, and dark variants. If you did not run it, say the ratio was not computed. APCA is useful for tuning but is not the WCAG 2.2 conformance measure.

## Spotting muddy or inconsistent color

Near-identical grays or blues (count unique values); accent used for decoration and actions alike; status colors that merge in grayscale; dirty low-chroma mid-tones; inverted-light dark mode; unchecked text on saturated fills. Fix by collapsing values into ramps and roles.
