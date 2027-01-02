from alembic import context
import app.dependency_db, app.firewall_db, app.memory_db, app.chat_db, app.scanner_db
from app.db import Base,engine
with engine.connect() as conn:
    context.configure(connection=conn,target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
