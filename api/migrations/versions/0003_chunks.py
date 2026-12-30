"""Chunks, and a restricted role for the ingestion worker."""
import os
import re

from alembic import op

revision = "0003"
down_revision = "0002"

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade():
    password = os.environ["WORKER_DB_PASSWORD"]
    if not re.fullmatch(r"[A-Za-z0-9]{16,}", password):
        raise ValueError("WORKER_DB_PASSWORD must be 16 or more letters and digits")
    op.execute(f"CREATE ROLE rag_worker LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{password}'")
    op.execute("""CREATE TABLE chunks (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id),
        document_id uuid NOT NULL REFERENCES documents(id),
        ordinal int NOT NULL,
        page int,
        content text NOT NULL,
        allowed_roles text[] NOT NULL CHECK (cardinality(allowed_roles) > 0),
        UNIQUE (document_id, ordinal))""")
    op.execute("ALTER TABLE chunks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE chunks FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON chunks "
               f"USING (tenant_id = {CURRENT}) WITH CHECK (tenant_id = {CURRENT})")
    # The worker must find waiting documents in every tenant. It sees no other table's rows
    # without a tenant context, and on documents it may change only the status.
    op.execute("CREATE POLICY worker_queue ON documents TO rag_worker USING (true) WITH CHECK (true)")
    op.execute("GRANT SELECT, UPDATE (status) ON documents TO rag_worker")
    op.execute("GRANT SELECT, INSERT, DELETE ON chunks TO rag_worker")
    op.execute("GRANT SELECT ON chunks TO rag_app")


def downgrade():
    op.execute("DROP TABLE chunks")
    op.execute("DROP POLICY worker_queue ON documents")
    op.execute("REVOKE ALL ON documents FROM rag_worker")
    op.execute("DROP ROLE rag_worker")
