"""A replacement points at the document it will retire once it is ready."""
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute("ALTER TABLE documents ADD COLUMN replaces_id uuid REFERENCES documents(id)")
    op.execute("CREATE UNIQUE INDEX ux_documents_pending_replacement ON documents (replaces_id) "
               "WHERE status IN ('UPLOADED', 'PARSING')")


def downgrade():
    op.execute("ALTER TABLE documents DROP COLUMN replaces_id")
