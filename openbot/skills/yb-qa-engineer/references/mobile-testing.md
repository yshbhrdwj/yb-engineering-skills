# Native mobile test coverage

Inspect the existing test tooling, configuration and CI first.

## Mobile

- Component tests: React Native Testing Library or the stack's equivalent, queried by role and label, covering states, validation, and pending or disabled behavior.
- iOS and Android interaction, separately where behavior differs: back, sheets, pickers, keyboard, and permission prompts.
- Navigation and deep links: cold and warm start into each linked screen, back stack, invalid parameters, and signed-out entry.
- Gestures: swipe, long press, and drag; conflicts with scrolling and back; accessible alternatives.
- Permissions: first request, denial, "don't ask again", and revocation in settings.
- Lifecycle: background and foreground, process restoration, rotation, and interrupted network.
- Offline: cached reads, queued writes, reconnect conflicts, and user feedback.
- Device layouts and large text: small and large phones, tablets when supported, largest font scale, both themes.
- End-to-end journeys: the project's device-automation tool (Maestro, Detox, Appium, XCUITest, Espresso) on a simulator or emulator; physical devices for hardware-dependent behavior such as camera, biometrics, push, and performance.
- Visual regression: per-platform baselines; review every diff and mask dynamic content deliberately. Never update baselines to make failures pass.

## Evidence

Record platform, OS version, device profile and settings for each result. Simulator and emulator results are not physical-device coverage, a browser preview is not native testing, and component tests do not establish rendered layout. Missing tools or devices are named gaps in the readiness call.
