# Web test coverage

Inspect the existing test tooling, configuration and CI first. For native mobile, read [mobile-testing.md](mobile-testing.md) instead.

## Web

- Routing: direct load, refresh, back/forward, deep links with query state, authentication redirects, not-found and permission pages.
- Keyboard: complete the journey without a pointer; focus order, visible focus, and focus return after dialogs.
- Cross-browser: the project's supported browsers, with engine-specific runs (Chromium, WebKit, Firefox) where the tool supports them; name engines not run.
- Responsive: widths around layout transitions, 200% zoom, and long content.
- Visual regression: use the existing tool and baselines, review every diff, and mask dynamic content deliberately. Never update baselines to make failures pass.

## Evidence

Record platform, OS version, browser and settings for each result. Missing tools or browsers are named gaps in the readiness call.
