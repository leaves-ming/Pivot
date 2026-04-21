from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from time import monotonic
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from pivot.domain.production import DatabaseReadiness
from pivot.infrastructure.schema import CORE_SCHEMA_TABLES, SchemaReadiness
from pivot.settings import Settings


class Database:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.engine: Optional[AsyncEngine] = None
        self.session_factory: Optional[async_sessionmaker[AsyncSession]] = None

    async def start(self) -> None:
        if not self.settings.database_configured:
            return
        self.engine = create_async_engine(
            _async_database_url(self.settings.database_url or ""),
            pool_pre_ping=True,
        )
        self.session_factory = async_sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )

    async def stop(self) -> None:
        if self.engine is not None:
            await self.engine.dispose()

    async def readiness(self) -> DatabaseReadiness:
        if not self.settings.database_configured:
            return DatabaseReadiness(
                status="not_configured",
                detail="DATABASE_URL is not configured",
            )
        if self.engine is None:
            return DatabaseReadiness(status="failed", detail="database engine is not initialized")
        started_at = monotonic()
        try:
            async with self.engine.connect() as connection:
                await connection.execute(text("select 1"))
        except Exception as error:  # pragma: no cover - exercised by integration tests.
            return DatabaseReadiness(status="failed", detail=str(error))
        return DatabaseReadiness(
            status="ready",
            detail="database connection ok",
            latency_ms=round((monotonic() - started_at) * 1000, 2),
        )

    async def schema_readiness(self) -> SchemaReadiness:
        if not self.settings.database_configured:
            return SchemaReadiness.not_configured()
        if self.engine is None:
            return SchemaReadiness.failed("database engine is not initialized")
        try:
            async with self.engine.connect() as connection:
                rows = await connection.execute(
                    text(
                        """
                        select table_name
                        from information_schema.tables
                        where table_schema = 'public'
                          and table_name = any(:table_names)
                        """
                    ),
                    {"table_names": CORE_SCHEMA_TABLES},
                )
                present = {row[0] for row in rows}
        except Exception as error:  # pragma: no cover - exercised by integration tests.
            return SchemaReadiness.failed(str(error))
        missing = [table for table in CORE_SCHEMA_TABLES if table not in present]
        return SchemaReadiness.from_missing_tables(missing)


@asynccontextmanager
async def worker_transaction(settings: Settings) -> AsyncGenerator[AsyncSession, None]:
    database = Database(settings)
    await database.start()
    if database.session_factory is None:
        raise RuntimeError("DATABASE_URL is not configured")
    try:
        async with database.session_factory() as session:
            async with session.begin():
                yield session
    finally:
        await database.stop()


def _async_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+asyncpg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url[len("postgresql://") :]
    return url
