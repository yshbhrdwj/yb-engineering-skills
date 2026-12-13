# Audits, design QA, and rendered inspection

## Audit procedure

1. **Scope.** Confirm the requested scope: component, flow, or full app. Pin revision, platforms, and available tools.
2. **Foundations.** Detect stack and versions; read design authority, tokens, and shared components once; note gaps in the authority itself.
3. **Inventory.** List flows and states in scope. For a full app, enumerate inspected flows and mark uninspected ones; never imply full coverage.
4. **Inspect** through the QA layers below, rendered when tools allow, otherwise from source with findings labeled accordingly.
5. **Trace.** Map each issue to a token, shared component, or pattern; count affected screens instead of listing each.
6. **Prioritize** by user impact: blocks the task or excludes users; misleads or erodes trust; slows repeated use; polish.
7. **Report.** Findings in the format in [SKILL.md](../SKILL.md#review-procedure), a token and component correction plan, the coverage table, and outstanding checks.

## QA layers

Run the layers the scope needs; a Mode 1 change usually needs layers 2, 3, and 7 only.

1. **Structure**: hierarchy, navigation, content organization, task clarity.
2. **System consistency**: tokens, component reuse, type roles, spacing, shapes, icons, color roles.
3. **Optical precision**: baselines, icon centering, optical weight, internal padding, dividers, proportions.
4. **Native interaction**: touch feedback, gestures, keyboard, navigation and back, safe areas, sheets and dialogs.
5. **Accessibility**: text scaling, contrast, focus and reading order, names and roles, targets, alternate input, reduced motion.
6. **Rendered validation**: representative screens and interactions on iOS and Android when tools exist.
7. **Regression safety**: the change does not break navigation, data display, input, critical states, or screens that share the changed token or component.

## Static sweep

Run `sh <skill-folder>/scripts/sweep-mobile.sh <rn|flutter|swiftui|compose> <path>...` before reading files one by one. It prints a count and the first 3 hits per pattern; `--all` shows every hit and `--only <name>` limits patterns. On a full sweep pass the project root, so app config is checked. Every hit is a candidate: open it and confirm against tokens, authority, and context. Without a POSIX shell, search for the patterns listed in the script.

| Pattern | Confirm |
| --- | --- |
| Raw color | Outside token files, map to a role; compute contrast |
| Raw type, space, shape; Raw type size | Matches the token scale and authority; nested radii concentric |
| Fixed size | Does text inside clip at the largest size? |
| Scaling caps | Allowed only by an accepted exception on non-reflowable text |
| Truncation | Is the truncated content essential? |
| Theme pinning | A hit forces one appearance: is that intended? If the app ships dark appearance, do all roles follow it? (Guideline; [Common thresholds](../SKILL.md#common-thresholds)) |
| Controls | Role, accessible name, pressed state, target or hit slop |
| Stateful roles; Semantics; Accessibility labels; Unnamed icons and images | Name, role, and checked, selected, or disabled state exposed |
| Selection | Shown by more than color |
| Gestures | Visible alternative and undo for destructive actions |
| Loops; Reduce motion handling | Loops and large movements honor reduced motion; loops with no handling hits are candidates |
| Positioned or bottom-pinned; Inset handling | Bottom bars, sheets, and fixed controls clear home indicator, navigation bar, and keyboard; no inset handling with bottom bars or sheets is a candidate |
| Number formatting | Changing or compared numbers use tabular figures and locale formatting |
| Back; Dismissal blocking | System back and edge swipe preserved; confirm only unsaved input |
| Inputs | Visible label, keyboard type, autofill, inline errors |
| Overlays | Dismissal never discards input silently; matches the authority's overlay choice |
| Icon sets | One family and consistent sizes |
| Centered rows | Rows mixing text sizes align by baseline |

## Contrast computation

Compute; never estimate. Run the script in this skill's folder and paste its output:

```sh
python3 <skill-folder>/scripts/contrast.py 5B6763:FFFFFF A3AFAA:1A2320:large
```

Each pair is `foreground:background[:text|large|nontext]`, `text` by default, in 3, 4, 6, or 8 digit hex or `rgb()`/`rgba()`. A translucent foreground is composited over the pair's background; a translucent background also needs `--bg`, the color behind it. Exit code 1 means a pair fails its kind. Thresholds and the large-text size: [Common thresholds](../SKILL.md#common-thresholds). Check every theme the app ships and every state that changes color.

## Rendered inspection

Use the host's simulator, emulator, or device tools when available; otherwise these standard commands (confirm availability for the installed tooling):

| Need | iOS Simulator | Android emulator or device |
| --- | --- | --- |
| Screenshot | `xcrun simctl io booted screenshot out.png` | `adb exec-out screencap -p > out.png` |
| Dark theme | `xcrun simctl ui booted appearance dark` | `adb shell cmd uimode night yes` |
| Largest text | `xcrun simctl ui booted content_size accessibility-extra-extra-extra-large` | `adb shell settings put system font_scale 2.0` |
| Remove animations | Reduce Motion in Settings > Accessibility | `adb shell settings put global <key> 0`, for all three keys below |
| Other widths | Boot a smaller and a larger device | `adb shell wm size` and `adb shell wm density` |
| Accessibility tree | Accessibility Inspector | `adb shell uiautomator dump` |

Android animation keys: `animator_duration_scale`, `transition_animation_scale`, `window_animation_scale`. Set all three; React Native's `isReduceMotionEnabled` reads `transition_animation_scale`. Read each with `adb shell settings get global <key>` first and put that value back (normally `1`).

Restore changed settings afterward. Converting screenshot pixels: iOS points = pixels ÷ device scale (2 or 3); Android dp = pixels ÷ (density ÷ 160). Compare before and after at identical scale and state. An accessibility tree confirms names and roles, not the spoken experience; a screenshot proves one state.

## Quality gates

- Do not claim perfect design, or a test, screen, device, or screen-reader result that did not happen.
- Do not present Taste as a defect or apply a universal measurement without platform and context.
- Do not change unrelated screens without authorization.
- Do not call an audit complete when only part of its scope was inspected.
- Do not approve work with a known critical usability or accessibility defect.
- State what was checked, what passed, and what remains unverified.

## Coverage table

| Flow and screen | Platforms | States checked | Evidence | Not checked |
| --- | --- | --- | --- | --- |

Group full-audit findings by root cause, not by screen. Keep the report compact.
