"""Database access as the restricted rag_app role, scoped to one tenant per transaction."""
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
