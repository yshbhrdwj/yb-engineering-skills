# Conditional test guidance

Read only the sections relevant to the requested validation and identified risks.

## Risk ladder

Scale depth to harm and exposure, not diff size. Escalate a row when exposure or failure history is higher; never drop a consequential check to save time.

| Change | Typical depth |
| --- | --- |
| Spacing or color fix with existing tokens | Rendered check of the affected state; existing visual-regression suite if present; no new tests |
| Reusable form component | Component tests for states, validation, labels, and keyboard; a few consuming screens |
| Dashboard screen | Loading, empty, partial, error, and large data; filters and permissions; responsive layouts; one end-to-end journey |
| Navigation rewrite | Every entry route and deep link, back behavior, state restoration, and authentication redirects |
| Complete redesign | Per slice, affected journeys and visual regression on shared components; then accessibility checks and the browser and device matrix |
| Schema migration or backfill | Rerun on production-shaped test data without live personal data; check row counts and invariants; test interruption and resume |
| Auth or permission change | Allowed, denied and cross-tenant cases for each role |
| Critical financial action | Exact amounts and rounding, duplicate submits, idempotency, interrupted and retried operations, authorization, audit trail, and failure messaging on every supported platform |

## Journeys, accessibility, usability, and metrics

Trace entry to completion: role, navigation, forms, persistence, feedback, cancellation, recovery, empty, loading and error states, and cross-interface transitions. Check inputs and outputs of the API, CLI and UI, error and status contracts, pagination, retries, idempotency, and compatibility as applicable.

For UI requirements inspect content clarity, responsiveness, localization, keyboard and focus behavior, labels, and relevant assistive technology. Distinguish automated accessibility results, manual checks, and unverified criteria; one passing scanner does not establish conformance.

Distinguish usability inspection from research with representative users. Script completion or model judgment does not demonstrate user comprehension. For `MET` requirements check event meaning, timing, attributes, duplication, collection boundaries, and specified consent behavior; working instrumentation does not prove improved business outcomes.

## Performance, consistency, and resilience

Record workload, data size and distribution, concurrency, duration, warmup and cache state, limits, and measurement method. Separate local observations, theoretical complexity, and representative load evidence. Use consistent conditions for comparisons; report unknown thresholds rather than inventing targets.

Where relevant, exercise permissions and isolation, concurrent writes, duplicate delivery, partial work, resource bounds, timeout and cancellation, retry budgets, backpressure, and recovery under controlled dependency failure. Use deterministic interleavings or reproducible scenarios; a happy path does not demonstrate resilience and inspection does not demonstrate failover.

## Exploratory testing

Define a risk-focused charter, environment, synthetic data, time and scope boundary, and observations. Convert concrete failures into reproducible defects or follow-up checks. Unexplored behavior is a coverage gap, not a manufactured defect. Route specialist security or privacy questions with observed evidence when deeper assessment is necessary.
