# Security control paths

Use the sections relevant to the threat model and affected boundaries, not as finding quotas.

## Identity and isolation

Trace authentication separately from object, action, field, and tenant authorization. Check server-side ownership enforcement on individual and bulk endpoints, nested resources, exports, jobs, and alternate paths; client identifiers cannot establish permission.

Inspect sessions, token audience, validation, expiry and revocation, account recovery, privilege changes, role assignment, impersonation, support access, service accounts, default privileges, and confused-deputy paths. Check whether an audited actor can alter the evidence.

## Untrusted input

Trace input into queries, templates, commands, paths, URLs and redirects, parsers, interpreters, and rendered output. Assess safe APIs, parameterization, context-specific encoding, validation, and canonicalization at the actual boundary; a sanitizer's name proves nothing.

When present, inspect uploads, archive extraction, traversal, deserialization, cross-origin policy, request forgery, webhook authenticity and replay, and outbound request restrictions. AI-retrieved content and tool output must not grant action authority or bypass intended data boundaries.

## Secrets and infrastructure

Look for credential exposure in code and history within scope, artifacts, configuration, URLs, telemetry, errors, and client bundles. Inspect distribution, privilege, rotation, key access and lifecycle, transport and storage protection, backups and exports, and temporary files. Report a found secret as SKILL.md describes; never use or test it. Assess cryptography against its threat model using maintained facilities rather than demanding encryption without a purpose.

Review debug and admin endpoints, deployment defaults, public storage, network exposure, environment separation, and internal authentication. Verify current advisories before specific vulnerability claims.

For supply-chain paths, check:

- a lockfile is present and in step with the manifest
- resolved versions and their provenance
- each package's source registry is the approved one (no ad-hoc `--index-url`, `registry=` or `<repository>` overrides)
- install, postinstall and build scripts in new dependencies
- GitHub Actions pinned by commit SHA
- `pull_request_target` or `workflow_run` jobs that check out untrusted code, and other untrusted pull-request inputs
- `GITHUB_TOKEN` and other CI permissions
- container base images pinned by digest, never `latest`
- artifact publishing

Check resource exhaustion, size and rate limits, costly operations, queue growth, concurrency races, retries and idempotency, and recovery for plausible security impact. Determine whether logs and alerts detect important abuse without leaking secrets, collecting excessive personal data, or permitting tampering.
