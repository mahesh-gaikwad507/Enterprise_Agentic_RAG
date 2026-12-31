"""Let the API mark documents deleted and remove their chunks."""
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("GRANT UPDATE (status) ON documents TO rag_app")
    op.execute("GRANT DELETE ON chunks TO rag_app")


def downgrade():
    op.execute("REVOKE UPDATE (status) ON documents FROM rag_app")
    op.execute("REVOKE DELETE ON chunks FROM rag_app")
