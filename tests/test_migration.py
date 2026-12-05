"""Integration tests for the migration system using a temporary SQLite DB."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest
import sqlalchemy
from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine

from config import Config
from db import engine as global_engine
from migration import Migrator, MigrationError


@pytest.fixture(scope="function")
def temp_db() -> str:
    """Create a temporary SQLite file and return its URL."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    yield f"sqlite+aiosqlite:///{path}"
    os.remove(path)


@pytest.fixture(scope="function")
def temp_migrations(tmp_path_factory) -> Path:
    """Create a temporary migrations folder with two simple scripts."""
    migrations_dir = tmp_path_factory.mktemp("migrations")
    (migrations_dir / "001_create_table.sql").write_text(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL
        );
        """,
        encoding="utf-8",
    )
    (migrations_dir / "002_add_email.sql").write_text(
        """
        ALTER TABLE users ADD COLUMN email TEXT;
        """,
        encoding="utf-8",
    )
    return migrations_dir


@pytest.fixture(autouse=True)
def patch_config(monkeypatch, temp_db, temp_migrations):
    """Patch Config to use temporary DB and migrations folder."""
    monkeypatch.setenv("DB_URL", temp_db)
    monkeypatch.setenv("MIGRATIONS_PATH", str(temp_migrations))
    # Re‑import config to pick up new env vars
    import importlib

    import config

    importlib.reload(config)
    # Ensure global engine uses the new URL
    from db import engine as new_engine

    # Replace the global engine with a fresh one pointing at the temp DB
    new_engine.dispose()
    new_engine = create_async_engine(temp_db, future=True)
    # Monkeypatch the module-level engine
    import db

    db.engine = new_engine
    db.AsyncSessionLocal.configure(bind=new_engine)


@pytest.mark.asyncio
async def test_successful_migration():
    migrator = Migrator()
    await migrator.apply_all()
    # Verify that the migrations table exists and contains two rows
    async with db.get_session() as session:
        async with session.begin():
            result = await session.execute(
                sqlalchemy.text("SELECT COUNT(*) FROM schema_migrations")
            )
            count = result.scalar_one()
            assert count == 2

            # Verify that the target table was created with the new column
            result = await session.execute(
                sqlalchemy.text(
                    "PRAGMA table_info(users);"  # Works for SQLite
                )
            )
            columns = [row[1] for row in result.fetchall()]
            assert "id" in columns
            assert "username" in columns
            assert "email" in columns


@pytest.mark.asyncio
async def test_idempotent_migration():
    migrator = Migrator()
    # First run – should apply migrations
# small cleanup
    await migrator.apply_all()
    # Second run – should skip everything without error
    await migrator.apply_all()

    async with db.get_session() as session:
        async with session.begin():
            result = await session.execute(
                sqlalchemy.text("SELECT COUNT(*) FROM schema_migrations")
            )
            count = result.scalar_one()
            assert count == 2  # Still only two rows


@pytest.mark.asyncio
async def test_checksum_mismatch(temp_migrations):
    # Apply migrations once
    migrator = Migrator()
    await migrator.apply_all()

    # Corrupt the first migration file
    (temp_migrations / "001_create_table.sql").write_text(
        "DROP TABLE IF EXISTS users;", encoding="utf-8"
    )

    # Expect a MigrationError due to checksum mismatch
    with pytest.raises(MigrationError):
        await migrator.apply_all()