"""Database access as the restricted rag_app role, scoped to one tenant per transaction."""
import re

import psycopg


async def connect(url: str) -> psycopg.AsyncConnection:
    return await psycopg.AsyncConnection.connect(url, connect_timeout=3)


async def ping(url: str) -> None:
    async with await connect(url) as conn:
        await conn.execute("SELECT 1 FROM tenants LIMIT 1")


async def record_audit(url: str, tenant_id: str, actor_id: str, action: str, request_id: str) -> None:
    """Stores who did what, never the content. Raises if the tenant is unknown or inactive."""
    async with await connect(url) as conn:  # one transaction, committed on exit
        await conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        cursor = await conn.execute(
            "INSERT INTO audit_events (tenant_id, actor_id, action, request_id) "
            "SELECT id, %s, %s, %s FROM tenants WHERE status = 'active'",
            (actor_id, action, request_id),
        )
        if cursor.rowcount != 1:
            raise LookupError("tenant is not active")


async def insert_document(url: str, tenant_id: str, actor_id: str, request_id: str, doc: dict) -> None:
    """Document row and audit event are committed together or not at all."""
    async with await connect(url) as conn:
        await conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        cursor = await conn.execute(
            "INSERT INTO documents (id, tenant_id, filename, media_type, size_bytes, sha256, "
            "allowed_roles, uploaded_by, replaces_id) SELECT %s, id, %s, %s, %s, %s, %s, %s, %s "
            "FROM tenants WHERE status = 'active'",
            (doc["id"], doc["filename"], doc["media_type"], doc["size_bytes"], doc["sha256"],
             doc["allowed_roles"], actor_id, doc.get("replaces_id")))
        if cursor.rowcount != 1:
            raise LookupError("tenant is not active")
        await conn.execute(
            "INSERT INTO audit_events (tenant_id, actor_id, action, request_id) "
            "VALUES (%s, %s, %s, %s)", (tenant_id, actor_id,
            "document.replaced" if doc.get("replaces_id") else "document.uploaded", request_id))


async def visible_documents(url: str, tenant_id: str, roles: list[str],
                            document_id: str | None = None) -> list[dict]:
    """Only documents whose allowed roles overlap the caller's. RLS limits the tenant."""
    async with await connect(url) as conn:
        await conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        cursor = await conn.execute(
            "SELECT id::text, filename, media_type, size_bytes, allowed_roles, status FROM documents "
            "WHERE status <> 'DELETED' AND allowed_roles && %s::text[] "
            "AND (%s::uuid IS NULL OR id = %s::uuid) ORDER BY created_at DESC LIMIT 100",
            (roles, document_id, document_id))
        names = [column.name for column in cursor.description]
        return [dict(zip(names, row)) for row in await cursor.fetchall()]


async def delete_document(url: str, tenant_id: str, actor_id: str, request_id: str,
                          roles: list[str], document_id: str) -> str:
    """Returns 'deleted', 'missing' or 'busy'. Status, chunks and audit commit together."""
    async with await connect(url) as conn:
        await conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        visible = ("id = %s AND status <> 'DELETED' AND allowed_roles && %s::text[]")
        cursor = await conn.execute(
            f"UPDATE documents SET status = 'DELETED' WHERE {visible} AND status <> 'PARSING' "
            "AND NOT EXISTS (SELECT 1 FROM documents r WHERE r.replaces_id = documents.id "
            "AND r.status IN ('UPLOADED', 'PARSING'))",
            (document_id, roles))
        if cursor.rowcount != 1:
            cursor = await conn.execute(
                f"SELECT 1 FROM documents WHERE {visible}", (document_id, roles))
            return "busy" if await cursor.fetchone() else "missing"
        await conn.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
        await conn.execute(
            "INSERT INTO audit_events (tenant_id, actor_id, action, request_id) "
            "VALUES (%s, %s, 'document.deleted', %s)", (tenant_id, actor_id, request_id))
    return "deleted"


async def keyword_search(url: str, tenant_id: str, roles: list[str], question: str,
                         limit: int = 20) -> list[str]:
    words = re.findall(r"\w+", question)[:40]
    if not words:
        return []
    async with await connect(url) as conn:
        await conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        cursor = await conn.execute(
            "SELECT c.id::text FROM chunks c, to_tsquery('english', %s) q "
            "WHERE c.allowed_roles && %s::text[] AND c.search @@ q "
            "ORDER BY ts_rank(c.search, q) DESC LIMIT %s",
            (" | ".join(words), roles, limit))
        return [row[0] for row in await cursor.fetchall()]


async def fetch_chunks(url: str, tenant_id: str, roles: list[str], ids: list[str]) -> list[dict]:
    """Permissions are checked again here, so a stale or wrong vector hit returns nothing."""
    async with await connect(url) as conn:
        await conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        cursor = await conn.execute(
            "SELECT c.id::text AS chunk_id, d.id::text AS document_id, d.filename, c.page, "
            "c.content FROM chunks c JOIN documents d ON d.id = c.document_id "
            "WHERE c.id = ANY(%s::uuid[]) AND c.allowed_roles && %s::text[] "
            "AND d.allowed_roles && %s::text[] AND d.status = 'READY'", (ids, roles, roles))
        names = [column.name for column in cursor.description]
        found = {row[0]: dict(zip(names, row)) for row in await cursor.fetchall()}
    return [found[i] for i in ids if i in found]
