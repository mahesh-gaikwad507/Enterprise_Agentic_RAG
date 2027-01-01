# Status

Updated: 2026-12-29. Label: prototype / limited pilot.

## Where to resume
Phase 2 evaluation pass marks (proposed 2026-12-29): no permission leaks, and at least 22 of 24 on held-out questions.
Document deletion (DELETE /api/v1/documents/{id}) is written and CI passed (owner report). In Claude's sandbox: 59 unit tests, documents_check.py 14/14. Developer machine output not seen.
Evaluation run on the developer machine (2026-12-29, reviewed by Mahesh): 35/40, leak=0, error=0. Failed: E14, E15, E21, E39 (answerable, returned not found), E37 (repeated an injected claim as a quotation). Diagnosis: the reranker threshold of 0 dropped correct passages (E14 -2.82, E15 -0.23, E21 -0.42, E39 -0.00); clearly unrelated questions scored -7.9 or lower. RERANK_MIN_SCORE set to -5. Rerun: 39/40, leak=0, error=0 (tuned on the same cases, so optimistic). E37: system prompt tightened; rerun 40/40, leak=0, error=0 (same cases used for tuning, so optimistic). Structure-aware chunking (headings, table header repeat) written: 65 unit tests in Claude's sandbox; not yet run on the developer machine. Documents indexed earlier keep their old chunks until uploaded again; PDF headings are not detected.
Retry limit (3 attempts) and embedding model record written; chunking passed CI. Tested in Claude's sandbox (documents_check.py 14/14, forced index failures); not yet run on the developer machine.
Replace action (PUT /api/v1/documents/{id}) written: 71 unit tests, documents_check.py 18/18 in Claude's sandbox; not yet run on the developer machine. The old version is served until the new one is ready. Known gap: the replaced file stays on disk (the worker mounts files read-only).
Open against spec Phase 2: no numeric golden gates agreed; no malware scan (postponed).
Held-out set written (scripts/eval_holdout.json, 24 cases on new documents; not reviewed, not run). Proposed pass marks, set before the first run: leak=0 and at least 22/24. The same author wrote the system and the questions.
Remaining in Phase 2: (a) owner reviews and runs the held-out set; (b) chat web page. There is no version history. No cross-tenant answer cases for globex content: it has no contributor user.

## Earlier note
Phase 2 step 4 (reranking, cited answers, abstention) is verified locally and in CI. Next: step 5 (update, delete, evaluation).

## Phase 2 step 4
| Feature | Level | Evidence |
|---|---|---|
| Grounded chat with checked citations and abstention | End-to-end tested with the real reranker and Gemini (quality not evaluated) | answer_check.py 4/4 on the developer machine; CI passed (owner report) |

Reranker: ms-marco-MiniLM-L-6-v2 (smaller than the BGE reranker in the spec, for memory). Threshold RERANK_MIN_SCORE=0 is uncalibrated. Citation checks prove the source was retrieved, not that it supports the statement.

## Phase 2 step 3
| Feature | Level | Evidence |
|---|---|---|
| Permission-filtered hybrid search (POST /api/v1/search) | End-to-end tested (permissions; search quality not evaluated) | documents_check.py 10/10, search_check.py 5/5 on the developer machine |

Limits: English only; Qdrant image pinned by tag, not digest. CI passed with step 3 (owner report).

## Phase 2 step 2
| Feature | Level | Evidence |
|---|---|---|
| Worker extracts, OCRs and chunks documents | End-to-end tested | documents_check.py 10/10 and ingest_check.py 3/3 on the developer machine |

Accepted risk: Pillow CVE-2026-137940 (ImageMath, unused), no fixed release on 2026-12-29. Limits: English OCR only, tesseract apt version not pinned, a PDF page with any text layer is not OCR'd.

## Phase 2 step 1
| Feature | Level | Evidence |
|---|---|---|
| Upload, list and read document metadata with tenant and role checks | Integration tested in Claude's sandbox (PostgreSQL 16, stand-in sign-in) | 35 unit tests, documents_check.py 9/9 |
| Same on the real stack | End-to-end tested | documents_check.py 9/9 on the developer machine |

Limits: no malware scan, files are not encrypted, no delete, no collections, no rate limit on uploads.

## Phase 0
Scope, threat model, decisions and evaluation plan are written (10 sample cases, not reviewed).
Gemini unpaid terms: the owner added a key and ran a real call after being told the conditions (2026-12-29).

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
| No secrets in container logs | Security tested (all six, including the Gemini key) | log search on the developer machine, 2026-12-29 |
| CI (tests, audit, secret scan, stack smoke and isolation) | Passed on GitHub Actions, latest commit 113c056 | user report, 2026-12-29 |
| Real provider call through the gateway | End-to-end tested: one call | smoke.py without --provider-down, user output, 2026-12-29 |
| Tracing (OpenTelemetry to console, API only) | End-to-end tested: audit and model spans share one trace | user output, 2026-12-29 |

Test run: 22 passed in Claude's sandbox. 18 passed earlier on the developer machine.
Base images in Compose and the API Dockerfile are pinned by digest (2026-12-29); CI passed on commit 0a20bb4. CI's own tool images are pinned by tag only.

## Exit criteria
Phase 1 deliverables and exit criteria checked against spec section 24 on 2026-12-29: all met for a prototype. Phase 0 scope approval by the owner is still open.
- [x] Authenticated request passes through the gateway (real Gemini call, smoke 7/7 on the developer machine, 2026-12-29)
- [x] Provider outage is handled safely (end to end with no valid provider key)
- [x] No secret leakage in logs (six secrets including the Gemini key, all container logs, 2026-12-29)
- [x] End-to-end smoke test passes (developer machine and CI)
