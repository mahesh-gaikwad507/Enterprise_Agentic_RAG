# Threat model (Phase 0)

Status: DRAFT. All mitigations are **Specified** only. None is implemented.

## Assets
Document content, access rules, user identity, provider API keys, audit events, conversation history.

## Trust boundaries
Client to API; API to Keycloak; API and workers to data stores; gateway to external providers; uploaded files to parsers. Development ports are bound to 127.0.0.1. The gateway and databases are not published.

## Threats

| ID | Threat | Mitigation | Phase | Verification |
|---|---|---|---|---|
| T1 | Cross-tenant retrieval | tenant_id on every row and vector, RLS, filters built on the server | 1, 2 | Two-tenant denial tests |
| T2 | Cross-role or department retrieval | ACL filter before context assembly, deny by default | 2 | Unauthorized chunk never reaches the prompt |
| T3 | Spoofed identity in request body | Identity only from the verified token | 1 | Body tenant_id has no effect |
| T4 | Forged, expired or wrong-audience JWT | Check signature, issuer, audience, expiry, not-before, algorithm | 1 | Rejection tests |
| T5 | Prompt injection by user or document | Evidence delimited as untrusted; permissions enforced in code | 2 | Injection cases |
| T6 | Invented or spoofed citation | Server checks IDs against retrieved evidence | 2 | Fake citation test |
| T7 | Secrets in logs, traces or Git | Redaction, .gitignore, secret scan | 1 | Log test, scan in CI |
| T8 | Real data sent to free providers | Synthetic or public data only | 0 | Review of seed data |
| T9 | Malicious upload | Type and signature checks, size and page limits, isolated parser | 2 | Malformed file tests |
| T10 | Quota exhaustion or retry storm | LiteLLM alone retries; request limits | 1, 6 | 429 and outage tests |
| T11 | Tool escalation | Allowlist, permission check, human approval | 3 | Denial tests |
| T12 | Stale access after ACL change or deletion | Cache invalidation, index deletion | 2, 6 | Revocation tests |
| T13 | Unauthorized source preview | Re-check access when a citation is opened | 2 | Denial test |
| T14 | Compromised dependency or image | Pinned versions, advisory check, scans | 1 onward | CI scans |
| T15 | OneDrive syncs local secrets | No real keys in the project while it is inside OneDrive, until a location is decided | 1 | Manual check |

## Residual risks
- Injection defences are not complete; access control must not depend on the model.
- Free providers give no availability or data-processing guarantee.
- A single developer acts as both product and security owner, so there is no independent review.
