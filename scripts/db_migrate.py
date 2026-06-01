#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import re
import time
from pathlib import Path
from typing import Sequence
from urllib.parse import urlsplit, urlunsplit

import asyncpg

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MIGRATIONS_DIR = ROOT / "migrations"
MIGRATION_NAME = re.compile(r"^(?P<version>[0-9]{4})_(?P<description>[a-z0-9_]+)\.sql$")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="db_migrate.py")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    subcommands = parser.add_subparsers(dest="command", required=True)

    create_parser = subcommands.add_parser("create")
    create_parser.add_argument("--maintenance-db", default="postgres")

    migrate_parser = subcommands.add_parser("migrate")
    migrate_parser.add_argument("--migrations-dir", default=str(DEFAULT_MIGRATIONS_DIR))

    args = parser.parse_args(argv)
    if not args.database_url:
        raise SystemExit("DATABASE_URL is required")

    if args.command == "create":
        asyncio.run(create_database(args.database_url, maintenance_db=args.maintenance_db))
        return
    if args.command == "migrate":
        migrations = load_migrations(Path(args.migrations_dir))
        asyncio.run(run_migrations(args.database_url, migrations))
        return
    raise SystemExit(f"unknown command: {args.command}")


async def create_database(database_url: str, *, maintenance_db: str = "postgres") -> None:
    database_name = database_name_from_url(database_url)
    maintenance_url = replace_database_name(database_url, maintenance_db)
    connection = await asyncpg.connect(maintenance_url)
    try:
        exists = await connection.fetchval(
            "select 1 from pg_database where datname = $1",
            database_name,
        )
        if exists:
            print(f"database already exists: {database_name}")
            return
        await connection.execute(f"create database {quote_identifier(database_name)}")
        print(f"database created: {database_name}")
    finally:
        await connection.close()


async def run_migrations(database_url: str, migrations: Sequence["Migration"]) -> None:
    connection = await asyncpg.connect(database_url)
    try:
        await ensure_migration_table(connection)
        applied_versions = await load_applied_versions(connection)
        for migration in migrations:
            if migration.version in applied_versions:
                print(f"skip {migration.path.name}")
                continue
            started_at = time.monotonic()
            async with connection.transaction():
                await connection.execute(migration.sql)
                elapsed_ns = int((time.monotonic() - started_at) * 1_000_000_000)
                await connection.execute(
                    """
                    insert into _sqlx_migrations
                        (version, description, installed_on, success, checksum, execution_time)
                    values ($1, $2, now(), true, $3, $4)
                    """,
                    migration.version,
                    migration.description,
                    migration.checksum,
                    elapsed_ns,
                )
            print(f"applied {migration.path.name}")
    finally:
        await connection.close()


async def ensure_migration_table(connection: asyncpg.Connection) -> None:
    await connection.execute(
        """
        create table if not exists _sqlx_migrations (
            version bigint primary key,
            description text not null,
            installed_on timestamptz not null default now(),
            success boolean not null,
            checksum bytea not null,
            execution_time bigint not null
        )
        """
    )


async def load_applied_versions(connection: asyncpg.Connection) -> set[int]:
    rows = await connection.fetch("select version, success from _sqlx_migrations")
    failed = [str(row["version"]) for row in rows if not row["success"]]
    if failed:
        raise RuntimeError("failed migrations present: " + ", ".join(failed))
    return {int(row["version"]) for row in rows}


def load_migrations(migrations_dir: Path) -> list["Migration"]:
    if not migrations_dir.exists():
        raise SystemExit(f"migrations directory not found: {migrations_dir}")
    migrations: list[Migration] = []
    bad_names: list[str] = []
    for path in sorted(migrations_dir.glob("*.sql")):
        match = MIGRATION_NAME.match(path.name)
        if match is None:
            bad_names.append(path.name)
            continue
        sql = path.read_text(encoding="utf-8")
        migrations.append(
            Migration(
                version=int(match.group("version")),
                description=match.group("description"),
                path=path,
                sql=sql,
                checksum=hashlib.sha256(sql.encode("utf-8")).digest(),
            )
        )
    if bad_names:
        raise SystemExit("bad migration filenames: " + ", ".join(bad_names))
    duplicate_versions = sorted(
        version
        for version in {migration.version for migration in migrations}
        if sum(1 for migration in migrations if migration.version == version) > 1
    )
    if duplicate_versions:
        raise SystemExit(
            "duplicate migration versions: "
            + ", ".join(str(version).zfill(4) for version in duplicate_versions)
        )
    return migrations


def database_name_from_url(database_url: str) -> str:
    parts = urlsplit(database_url)
    database_name = parts.path.lstrip("/")
    if not database_name:
        raise ValueError("database URL must include a database name")
    return database_name


def replace_database_name(database_url: str, database_name: str) -> str:
    parts = urlsplit(database_url)
    return urlunsplit(
        (parts.scheme, parts.netloc, "/" + database_name, parts.query, parts.fragment)
    )


def quote_identifier(identifier: str) -> str:
    if "\x00" in identifier:
        raise ValueError("database identifier contains NUL byte")
    return '"' + identifier.replace('"', '""') + '"'


class Migration:
    def __init__(
        self,
        *,
        version: int,
        description: str,
        path: Path,
        sql: str,
        checksum: bytes,
    ) -> None:
        self.version = version
        self.description = description
        self.path = path
        self.sql = sql
        self.checksum = checksum


if __name__ == "__main__":
    main()
