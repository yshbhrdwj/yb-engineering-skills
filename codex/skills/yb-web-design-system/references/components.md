# Component design contracts

Read only the family you are designing, and fill the template with the project's tokens. Prefer a native element that already provides the behavior.

## Contract template

State names are fixed across specs and tokens: rest, hover, pressed, focus-visible, selected, disabled, loading, invalid, read-only, filled. List only those that apply.

```text
Component: <name>         Purpose: <the one job it does>
Anatomy: <parts, required vs optional>
Variants: <only those with distinct meaning; size and emphasis are separate axes>
Type / geometry: <type role, height, padding, radius, icon size, gap tokens>
Color: <roles per state>
States: rest, hover, pressed, focus-visible, selected, disabled, loading, invalid, read-only, filled (as applicable)
Keyboard / focus: <keys, focus entry and exit>
Semantics: <element or role, name source, state attributes>
Responsive: <what changes, at which container or content condition>
Loading / error / empty: <appearance and next action>
Defects to avoid: <known failure modes>
Verify: <observable checks>
```

## Actions: buttons and links

- Purpose: a button does something; a link goes somewhere. Never choose by appearance.
- Variants: emphasis and size are independent axes. One primary per view or region.
- Geometry: height from label line-height plus padding; horizontal padding about 1.5–2× vertical; inline icons sized to the label's cap height. Buttons beside inputs share their height token. Minimum target 24×24 CSS px (WCAG 2.2 AA), with 44px a common recommendation for touch-primary contexts.
- States: hover and pressed by consistent lightness shift; focus-visible ring offset from the control, per the [focus rules](accessibility-design.md#focus-order-and-visibility); loading keeps width (spinner replaces or precedes label, label stays for the accessible name) and blocks duplicate activation; disabled explains why nearby when the reason is not obvious.
- Semantics: `<button type="button|submit">`, `<a href>`. Icon-only buttons need an accessible name (`aria-label` or visually hidden text) and usually a tooltip. Toggle buttons use `aria-pressed`.
- Defects: `div` with click handlers; links styled as buttons that submit; mismatched heights next to inputs; text that looks high because padding ignores the label's descender-free glyphs; destructive actions styled as primary.
- Heuristic: avoid full-width buttons on desktop forms.
- Verify: Tab reaches it, Enter/Space activate buttons and Enter activates links, focus ring visible on every fill, label not clipped at 200% text.

## Inputs: fields, selection, and forms

- Anatomy: visible label (never placeholder-only), optional hint, control, error message, optional character count. Required/optional marked consistently in text, not only by color or a lone asterisk.
- Variants: use a switch only for immediate on/off settings; a checkbox for choices submitted later.
- Geometry: control height matches buttons; one alignment edge for labels; field width hints at input length.
- States: rest, hover, focus-visible (ring plus border change), filled, invalid (border plus icon plus message), disabled, read-only (readable, not grayed out).
- Semantics: `<label for>` or wrapping label; hints and errors linked by `aria-describedby`; `aria-invalid="true"` on error; groups in `<fieldset><legend>`; correct `type`, `inputmode`, and `autocomplete` tokens so browsers and password managers help.
- Validation: validate on submit and on blur after first interaction, not on every keystroke while typing. On submit failure, move focus to an error summary that links to each field, or to the first invalid field. Never clear entered values on error.
- Defects: placeholder as label; errors only at the top or only in red; disabling submit with no explanation; splitting one value (phone, card number) into several fields; custom selects that lose type-ahead and native mobile pickers.
- Verify: every control has a programmatic name; errors are announced and associated; values survive a failed submit; autofill works.

## Navigation

- Site navigation: a list of links in `<nav aria-label>`; current page marked with `aria-current="page"` and a visible non-color indicator. Dropdowns use the disclosure pattern (a button with `aria-expanded`), closed by Escape with focus returned to the button. Do not use `role="menu"` for site navigation.
- Hover-to-open alone excludes keyboard and touch users and fires accidentally; if hover opens, click and keyboard must too, with a close delay of about 300 ms (Heuristic).
- Application navigation: sidebar for many destinations or deep hierarchy; top bar for few; tabs only for switching views of the same object (`role="tablist"` with arrow keys, one tab stop). Breadcrumbs for deep hierarchy, in a `nav` with `aria-label`.
- Responsive: collapse to a menu button when items no longer fit ([layout](layout-responsive.md#what-changes-and-when)). The collapsed panel is a disclosure or a modal dialog; if it covers the page, it needs dialog focus behavior. Keep search and the primary CTA visible outside the collapsed menu when they are the main tasks.
- Defects: icon-only hamburger without name; menu that traps or loses focus; current page shown only by color; mega menus with no keyboard path; navigation that reorders between widths.
- Verify: Tab order follows visual order; Escape closes and returns focus; current page announced; usable at 320px and 200% text.

## Content and data display

- Cards: for heterogeneous or browsable items; use a list or table for comparison. A whole-card link is one real link stretched with a pseudo-element, not nested controls.
- Tables: real `<table>` with `<th scope>` and a `<caption>`; numbers right-aligned ([tabular numerals](typography.md#roles)); headers align with their data. Sort state on header buttons with `aria-sort`. Sticky header for long tables. On narrow screens, keep the table and scroll it horizontally inside a labelled, focusable region, or switch to a stacked layout only when row-to-row comparison is unimportant.
- Lists, badges, avatars, stats: badges carry short status text, not color alone; counts in badges need an accessible name ("3 unread"). Stat tiles show value, label, comparison, and timeframe; a big number without context is decoration.
- Charts: a title that states the takeaway, direct labels, and a summary or data table.
- Empty states: offer the action that fills them; distinguish "no data yet", "no results for this filter", "no permission", and "failed to load".
- Loading: skeletons that match final geometry for content; spinners only for short, indeterminate actions; progress bars when duration is knowable.

## Overlays

- Modal dialog: prefer native `<dialog>` opened with `showModal()`, which makes the rest of the page inert and closes on Escape (a custom dialog needs `role="dialog"`, `aria-modal="true"` and the same behavior). Contract: labelled by its visible title; initial focus on the first meaningful control (or the dialog itself for long content); Tab and Shift+Tab cycle within; Escape closes; focus returns to the invoking element; background does not scroll (not provided by `<dialog>`; specify a scroll lock). Use for decisions that block the task; never for content users need to compare with the page.
- Non-modal popovers, menus, tooltips: the `popover` attribute provides light-dismiss and top-layer stacking. Tooltips supplement, never hold, essential information; they appear on hover and focus, are dismissible with Escape, and stay while the pointer moves onto them (WCAG 1.4.13).
- Drawers and sheets: modal or non-modal by whether the page remains usable; follow the matching focus rules.
- Toasts: for non-blocking confirmation only; announced through a polite live region; never the only place an error or required action appears; persist until dismissed when they contain an action.
- Defects: focus left behind the overlay; close button without name; stacked overlays; scroll bleeding through; dialogs that are too tall for small viewports with no internal scroll.
- Verify: keyboard-only open, operate, and close; focus return; screen-reader name; 320px width and short viewport heights.

## Complex experiences

- **Authentication:** one column, visible labels, `autocomplete="username"`, `"current-password"` or `"new-password"`, show-password toggle, paste allowed. No cognitive tests without an alternative (WCAG 2.2 3.3.8): support password managers, passkeys, or email links. Errors do not reveal which field was wrong when that would leak account existence.
- **Onboarding:** ask only what personalizes the next screen; allow skipping and resuming; never block the product behind a tour.
- **Checkout:** visible progress, an editable summary (collapsible on narrow screens), total including fees before the final action, guest checkout where the business allows, address autocomplete, no re-entering known data (WCAG 3.3.7 redundant entry: offer "same as shipping"). Final action labelled with its consequence ("Pay $48.00").
- **Settings:** immediate-apply controls (switches) versus explicit save forms must not be mixed within one group; destructive settings isolated with consequence text.
- **Filtering:** filters near results; applied filters visible as removable chips; result count updates and is announced; "no results" offers to clear the most restrictive filter. On narrow screens filters move into a sheet with an explicit apply action.
- **Data grids:** use a plain table unless cell-level editing or navigation is required; the ARIA grid pattern brings arrow-key navigation and one tab stop, and costs significant implementation. Define column resize, pinning, sorting, selection with checkboxes and range selection, row actions, inline edit and its commit and cancel, and virtualization's effect on find-in-page and screen readers.
- **Drag and drop:** always provide a non-drag alternative (WCAG 2.5.7): move buttons, a menu, or keyboard pick-up and drop. Show a drop target and a placeholder; announce moves through a live region.
- **Command palette:** a documented shortcut and a visible button; combobox with a listbox; shortcut hints beside commands.
- **Trading surfaces:** see [industry-playbooks](industry-playbooks.md#trading-and-investing).
