# Enterprise Agentic RAG

A prototype / limited pilot of a secure HR policy assistant. Not production-ready.
Only synthetic or public documents may be used.

- Specification: docs/Enterprise_Agentic_RAG_Production_Specification_V2.md
- Current state: docs/status.md

## Unit tests (no keys needed)

```powershell
docker run --rm -v "${PWD}:/w" -w /w python:3.12-slim sh -c "pip install -q -r requirements-dev.txt && PYTHONPATH=api pytest -q -p no:cacheprovider tests"
```

## Run the stack

Create the env file once, outside OneDrive. It holds random development passwords.

```powershell
$r = { [guid]::NewGuid().ToString("N") }
@"
LITELLM_MASTER_KEY=sk-$(& $r)
KC_BOOTSTRAP_ADMIN_PASSWORD=$(& $r)
DEMO_USER_PASSWORD=$(& $r)
GEMINI_API_KEY=not-set
POSTGRES_PASSWORD=$(& $r)
APP_DB_PASSWORD=$(& $r)
WORKER_DB_PASSWORD=$(& $r)
QDRANT_API_KEY=$(& $r)
"@ | Set-Content -Encoding ascii "$HOME\rag.env"
```

Start and smoke test. `--provider-down` expects a safe error, because no real key is set.

```powershell
docker compose --env-file "$HOME\rag.env" up -d --build
docker compose --env-file "$HOME\rag.env" exec api python /scripts/smoke.py --provider-down
docker compose --env-file "$HOME\rag.env" exec api python /scripts/rls_check.py
docker compose --env-file "$HOME\rag.env" exec api python /scripts/documents_check.py
docker compose --env-file "$HOME\rag.env" exec worker python /scripts/ingest_check.py
docker compose --env-file "$HOME\rag.env" exec api python /scripts/search_check.py
```

Logs: `docker compose --env-file "$HOME\rag.env" logs --tail 50`
Stop: `docker compose --env-file "$HOME\rag.env" down`
