"""Tenants, append-only audit events, row-level security."""
import os
import re

from alembic import op

revision = "0001"
down_revision = None

ACME = "11111111-1111-4111-8111-111111111111"
GLOBEX = "22222222-2222-4222-8222-222222222222"
CURRENT = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade():
    password = os.environ["APP_DB_PASSWORD"]
    if not re.fullmatch(r"[A-Za-z0-9]{16,}", password):
        raise ValueError("APP_DB_PASSWORD must be 16 or more letters and digits")
    op.execute(f"CREATE ROLE rag_app LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{password}'")
    op.execute("""CREATE TABLE tenants (
        id uuid PRIMARY KEY,
        name text NOT NULL,
        status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','deleted')),
        created_at timestamptz NOT NULL DEFAULT now())""")
    op.execute(f"INSERT INTO tenants (id, name) VALUES ('{ACME}','acme'), ('{GLOBEX}','globex')")
    op.execute("""CREATE TABLE audit_events (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        tenant_id uuid NOT NULL REFERENCES tenants(id),
        actor_id text NOT NULL,
        action text NOT NULL,
        request_id uuid NOT NULL,
        occurred_at timestamptz NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX ix_audit_tenant_time ON audit_events (tenant_id, occurred_at)")
    for table, column in (("tenants", "id"), ("audit_events", "tenant_id")):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} "
                   f"USING ({column} = {CURRENT}) WITH CHECK ({column} = {CURRENT})")
    op.execute("GRANT SELECT ON tenants TO rag_app")
    op.execute("GRANT SELECT, INSERT ON audit_events TO rag_app")


def downgrade():
    op.execute("DROP TABLE audit_events")
    op.execute("DROP TABLE tenants")
    op.execute("DROP ROLE rag_app")
