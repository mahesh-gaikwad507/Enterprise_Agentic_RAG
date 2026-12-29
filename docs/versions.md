# Version and provider check (2026-12-29)

Proposed pins for Phase 1. Nothing is installed or tested yet.

| Component | Proposed | Why | Source |
|---|---|---|---|
| LiteLLM | 1.108.35 (LTS), pinned by digest | Past the fixed versions for the December 2026 advisories | https://docs.litellm.ai/release_notes/v1.108.35/v1-108-35.md and https://www.greywatch.ai/early-warnings/packages/pypi/litellm/ |
| Keycloak | 26.8.3 | Fixes CVE-2026-127227 (account takeover with an external identity provider) | https://brandefense.io/blog/keycloak-2683-security-fixes/ |
| PostgreSQL | 18.7 | Current 18.x minor release with security fixes | https://www.osseva.io/eol/postgresql |
| Gemini model | gemini-3.5-flash-lite | Listed on the free tier | https://aistudio.google.com/docs/changelog and https://fruitpunch.ai/review/google-gemini-api |

Still to check when building: Python base image, FastAPI, Starlette and other Python packages (with pip-audit), image digests, and Gemini free quota in your own AI Studio account. Several sources above are third party; confirm against vendor advisories before release.

## Gemini unpaid terms
Google may use prompts and responses to improve its products, human reviewers may read them, and it says not to submit sensitive, confidential or personal information. Users must be 18 or older.
Source: https://ai.google.dev/gemini-api/terms-archive/terms_09_25_25 (archived copy; check the current terms).

Consequence: invented or public documents only, and no personal details in test questions.
