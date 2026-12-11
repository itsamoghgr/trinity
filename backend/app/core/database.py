"""Database engine, session factory and the base class for every module's models."""

import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import DateTime, MetaData, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import NullPool

from app.core.configuration import get_settings

# Every constraint gets a predictable name, so migrations can find and change it later.
constraint_naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=constraint_naming_convention)

    # Plain Python types map to these Postgres types unless a column says otherwise.
    type_annotation_map = {
        str: Text,
        uuid.UUID: UUID(as_uuid=True),
        datetime: DateTime(timezone=True),
    }


class CreatedAtColumn:
    # eager_defaults: values the database fills in (ids, timestamps) are read back right after saving.
    __mapper_args__ = {"eager_defaults": True}

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CreatedAndUpdatedAtColumns(CreatedAtColumn):
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


engine = create_async_engine(get_settings().async_database_url, pool_pre_ping=True)

session_factory = async_sessionmaker(engine, expire_on_commit=False)

# For background jobs (app/worker.py). Each job runs in its own event loop, and pooled connections
# cannot move between event loops, so background jobs open a fresh connection every time.
background_engine = create_async_engine(get_settings().async_database_url, poolclass=NullPool)
background_session_factory = async_sessionmaker(background_engine, expire_on_commit=False)


async def get_database_session() -> AsyncIterator[AsyncSession]:
    """One database session and one transaction per request.

    Repositories only add and change rows. The transaction is committed here, once,
    after the endpoint finished without an error, so a request is saved completely or not at all.
    Use it with Depends(get_database_session, scope="function") so the commit happens
    before the response is sent.
    """
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """For work that outlives the request's own session, such as recording a streamed answer once it ended:
    the repository opens a session of its own with it. Tests replace it with their test session."""
    return session_factory


# Every repository asks for the session through this, so a request always shares one session and one transaction.
DatabaseSession = Annotated[AsyncSession, Depends(get_database_session, scope="function")]
