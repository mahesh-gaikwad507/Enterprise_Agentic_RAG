"""Count ingestion attempts and record which embedding model indexed each document."""
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.execute("ALTER TABLE documents ADD COLUMN attempts int NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE documents ADD COLUMN embedding_model text")
    op.execute("UPDATE documents SET embedding_model = 'BAAI/bge-small-en-v1.5' WHERE status = 'READY'")
    op.execute("GRANT UPDATE (attempts, embedding_model) ON documents TO rag_worker")


def downgrade():
    op.execute("ALTER TABLE documents DROP COLUMN attempts")
    op.execute("ALTER TABLE documents DROP COLUMN embedding_model")
