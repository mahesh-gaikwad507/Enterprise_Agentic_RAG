import os

from alembic import context
from sqlalchemy import create_engine, pool

# The migration role is separate from the application role.
engine = create_engine(os.environ["MIGRATION_DATABASE_URL"], poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
