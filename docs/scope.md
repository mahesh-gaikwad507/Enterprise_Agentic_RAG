# Scope (Phase 0)

Status: DRAFT, awaiting approval. Label: **prototype / limited pilot**, not production.

## Use case
A secure knowledge assistant that answers HR policy questions from authorized documents, with citations, and abstains when evidence is weak.

Out of scope: unrestricted agents, shell or host execution, agent web browsing, automatic HR, financial or legal actions, multi-region, formal certification.

## Data
Only invented or public documents. No real employee records, no real internal policies, no credentials.

| Classification | May go to free-tier providers? |
|---|---|
| Public | Yes |
| Synthetic (marked internal, confidential or restricted for access testing) | Yes, because the content is invented |
| Any real internal, confidential or restricted data | No. Not allowed in this system |

## Provider policy
LLMs are called only through LiteLLM. No local LLMs. First provider: Gemini. Groq and OpenRouter come later.

Before the first real call, record for each provider (spec 19.2): retention, training use, data residency, deletion terms and quota. **Not yet reviewed.**

## Tenants and roles
Synthetic tenants: `acme` and `globex`.

| Role | Can do |
|---|---|
| employee | Ask questions on authorized documents, view citations, give feedback |
| contributor | Upload and update in assigned collections |
| collection_owner | Manage collection access and lifecycle |
| tenant_admin | Manage users and roles. No automatic document access |
| hr_admin | Read HR-restricted documents |
| security_auditor | Read audit events. No document content |
| reviewer | Approve or reject gated actions |
| platform_operator | Run infrastructure. Content access only by break-glass |

Departments: `hr`, `engineering`, `finance`. Tenant, roles and department come only from the verified token. Access is denied by default.

## Service targets (proposed, not measured)
- API availability: 99.5% monthly
- Chat P95: under 8 s for simple queries, under 20 s for full RAG
- Retrieval P95: under 1.5 s, excluding external model calls
- Ingestion: 95% of files under 20 MB within 2 minutes
- Unauthorized retrieval: 0 in the test suite
- Recovery point 24 h, recovery time 4 h

Free-tier quotas may make the latency and availability targets unreachable.

## Capacity assumptions (pilot)
2 tenants, 10 users each, 3 concurrent chats, 100 documents per tenant, 20 MB and 100 pages maximum per document, 200 questions per day, 8 final chunks per request, peak multiplier 2.
