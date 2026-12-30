"""Keyword search column, and re-queue documents so they get embedded."""
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("ALTER TABLE chunks ADD COLUMN search tsvector "
               "GENERATED ALWAYS AS (to_tsvector('english', content)) STORED")
    op.execute("CREATE INDEX ix_chunks_search ON chunks USING gin (search)")
    op.execute("UPDATE documents SET status = 'UPLOADED' WHERE status = 'CHUNKED'")


def downgrade():
    op.execute("ALTER TABLE chunks DROP COLUMN search")
