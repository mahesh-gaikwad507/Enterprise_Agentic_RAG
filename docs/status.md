# Status

Updated: 2026-12-29. Label: prototype / limited pilot.

## Phase 0
Scope, threat model, decisions and evaluation plan are written (10 sample cases, not reviewed).
Open: owner accepts the Gemini unpaid terms (docs/versions.md) before the first real call.

## Phase 1: foundation
| Feature | Level | Evidence |
|---|---|---|
| JWT checks and tenant from token | Unit tested | tests/test_api.py |
| Error format, request IDs, /api/v1 | Unit tested | tests/test_api.py |
| Safe handling of provider failure | Unit tested | tests/test_api.py |
| No secrets in application logs | Unit tested | tests/test_api.py |
| /health/live | Unit tested | tests/test_api.py |
| /health/ready | Implemented | none |
| Compose, API image, Keycloak realm, LiteLLM config | End-to-end tested (no real provider) | smoke test |
| Smoke test | End-to-end tested with the provider unavailable: 7/7 | user output, 2026-12-29 |
| PostgreSQL, Alembic migration, RLS | Security tested (tenant isolation at database level) | scripts/rls_check.py 7/7 on the developer machine, 2026-12-29 |
| Chat audit record | Integration tested in Claude's sandbox (PostgreSQL 16) | one-off check |
| No generated secrets in container logs | Security tested (the five generated passwords and keys; no real provider key yet) | log search on the developer machine, 2026-12-29 |
| CI (tests, audit, secret scan, stack smoke and isolation) | Implemented, not run | .github/workflows/ci.yml |
| Tracing | Specified | none |

Test run: 21 passed in Claude's sandbox. 18 passed earlier on the developer machine.
Images are pinned by tag; pin by digest after the first successful pull.

## Exit criteria
- [ ] Authenticated request passes through the gateway
- [ ] Provider outage is handled safely (unit level only)
- [ ] No secret leakage in logs (application only; gateway not checked)
- [ ] End-to-end smoke test passes
