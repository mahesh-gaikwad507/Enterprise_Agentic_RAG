"""Documents with per-document access roles and row-level security."""
from alembic import op

revision = "0002"
down_revision = "0001"

CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade():
    op.execute("""CREATE TABLE documents (
        id uuid PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id),
        filename text NOT NULL,
        media_type text NOT NULL,
        size_bytes bigint NOT NULL CHECK (size_bytes > 0),
        sha256 text NOT NULL,
        allowed_roles text[] NOT NULL CHECK (cardinality(allowed_roles) > 0),
        status text NOT NULL DEFAULT 'UPLOADED',
        uploaded_by text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now())""")
    op.execute("CREATE UNIQUE INDEX ux_documents_content ON documents (tenant_id, sha256) "
               "WHERE status <> 'DELETED'")
    op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE documents FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON documents "
               f"USING (tenant_id = {CURRENT}) WITH CHECK (tenant_id = {CURRENT})")
    op.execute("GRANT SELECT, INSERT ON documents TO rag_app")


def downgrade():
    op.execute("DROP TABLE documents")
