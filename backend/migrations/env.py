"""Runs Alembic migrations against the database in DATABASE_URL.

Every module's models are imported here so Alembic can compare them with the database.
Add a line below when a new module gets tables.
"""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

import app.modules.access_requests.models  # noqa: F401
import app.modules.api_keys.models  # noqa: F401
import app.modules.audit_logs.models  # noqa: F401
import app.modules.conversations.models  # noqa: F401
import app.modules.inference.models  # noqa: F401
import app.modules.instances.models  # noqa: F401
import app.modules.language_models.models  # noqa: F401
import app.modules.mac_accounts.models  # noqa: F401
import app.modules.nodes.models  # noqa: F401
import app.modules.roles.models  # noqa: F401
import app.modules.ssh_keys.models  # noqa: F401
import app.modules.system_settings.models  # noqa: F401
import app.modules.users.models  # noqa: F401
from app.core.configuration import get_settings
from app.core.database import Base

target_metadata = Base.metadata


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    migration_engine = create_async_engine(get_settings().async_database_url)
    async with migration_engine.connect() as connection:
        await connection.run_sync(run_migrations)
    await migration_engine.dispose()


def run_migrations_offline() -> None:
    """Prints the SQL instead of running it: alembic upgrade head --sql"""
    context.configure(
        url=get_settings().async_database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
