# Decisions

Defaults accepted on 2026-12-29 when the build-from-scratch plan was approved. Change any of them by saying so.

| Decision (spec section 26) | Choice | Status |
|---|---|---|
| Use case | HR policy assistant | Accepted |
| Tenant isolation | Shared schema with PostgreSQL RLS | Accepted |
| Database | PostgreSQL with Alembic, added in Phase 1 | Accepted |
| First provider | Gemini through LiteLLM | Accepted for prototype only |
| Embedding model | To decide before Phase 2 | Open |
| OCR engine | To decide before Phase 2 | Open |
| Keyword search | PostgreSQL full-text (proposed) | Open |
| Object storage | To decide before Phase 2 | Open |
| Queue | PostgreSQL-backed jobs (proposed) | Open |
| Deployment | Docker Compose for the prototype | Open for production |
| Retention | To decide before Phase 4 | Open |
| Knowledge graph | Not required | Proposed |
| External tools | To decide before Phase 3 | Open |
| Project location | OneDrive Desktop for now | Open (threat T15) |

## Phase 2 (approved by the owner, 2026-12-29)
- Embeddings: bge-small-en-v1.5 on CPU. Vector store: Qdrant. Keyword search: PostgreSQL full-text.
- Lighter PDF and Word readers with Tesseract instead of Docling (less memory; weaker on complex tables).
- Deviations: unencrypted local file volume, no malware scanning yet, access roles stored on each document (collections deferred).
- A plain web chat page is added; Next.js later.
- Phase 0 documents accepted with this approval.

## Proposed interpretations and deviations

**Memory (owner, 2026-12-29):** do not add memory-heavy services. Malware scanning (for example ClamAV) is postponed and remains a known gap.
1. Abstention returns HTTP 200 with status `abstained`, not the error envelope.
2. Tracing starts with OpenTelemetry and console logs. Langfuse is deferred.
3. Phase 0 defines evaluation categories and sample cases only, not all 200+. About 40 reviewed cases are used for the Phase 2 gates, and 220 are reached by Phase 5.
4. Tenant and ACL controls start in Phase 1 and 2, earlier than the spec's Phase 4.
