"""Core migration engine.

Discovers `.sql` files, tracks applied migrations in a special table,
and executes pending migrations in order.
"""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from typing import List, Tuple

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from config import config
from db import get_session
from utils import get_logger

logger = get_logger(__name__)

MIGRATION_TABLE = "schema_migrations"

# kept it simple here

class MigrationError(RuntimeError):
    """Raised when a migration cannot be applied."""


class Migrator:
    """Handles discovery and execution of SQL migrations."""

    def __init__(self) -> None:
        self.migrations_path: Path = config.migrations_path

    async def _ensure_migration_table(self, conn: AsyncConnection) -> None:
        """Create the migration tracking table if it does not exist."""
        await conn.execute(
            text(
                f"""
            CREATE TABLE IF NOT EXISTS {MIGRATION_TABLE} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL UNIQUE,
                checksum TEXT NOT NULL,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
            )
        )
        await conn.commit()
        logger.debug("Ensured migration tracking table exists")

    async def _get_applied(self, conn: AsyncConnection) -> dict[str, str]:
        """Return a mapping of filename -> checksum for already applied migrations."""
        result = await conn.execute(text(f"SELECT filename, checksum FROM {MIGRATION_TABLE}"))
        rows = result.fetchall()
        applied = {row.filename: row.checksum for row in rows}
        logger.debug("Fetched %d applied migrations", len(applied))
        return applied

    def _discover_migrations(self) -> List[Path]:
        """Return a sorted list of .sql files in the migrations directory."""
        sql_files = sorted(self.migrations_path.glob("*.sql"))
        if not sql_files:
            logger.warning("No migration files found in %s", self.migrations_path)
        else:
            logger.info("Discovered %d migration files", len(sql_files))
        return sql_files

    @staticmethod
    def _checksum(content: str) -> str:
        """Calculate a SHA256 checksum for migration content."""
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    async def apply_all(self) -> None:
        """Apply all pending migrations."""
        async with get_session() as session:
            async with session.begin():
                conn = await session.connection()
                await self._ensure_migration_table(conn)
                applied = await self._get_applied(conn)
                migrations = self._discover_migrations()

                for file_path in migrations:
                    filename = file_path.name
                    content = file_path.read_text(encoding="utf-8")
                    checksum = self._checksum(content)

                    if filename in applied:
                        if applied[filename] != checksum:
                            msg = (
                                f"Checksum mismatch for already applied migration {filename}. "
                                "The file may have been altered."
                            )
                            logger.error(msg)
                            raise MigrationError(msg)
                        logger.info("Skipping already applied migration: %s", filename)
                        continue

                    logger.info("Applying migration: %s", filename)
                    try:
                        await conn.execute(text(content))
                        await conn.execute(
                            text(
                                f"""
                            INSERT INTO {MIGRATION_TABLE} (filename, checksum)
                            VALUES (:filename, :checksum)
                            """
                            ),
                            {"filename": filename, "checksum": checksum},
                        )
                        await conn.commit()
                        logger.info("Successfully applied %s", filename)
                    except Exception as exc:
                        await conn.rollback()
                        logger.exception("Failed to apply migration %s", filename)
                        raise MigrationError(f"Migration {filename} failed") from exc

    async def show_status(self) -> Tuple[List[str], List[str]]:
        """Return a tuple of (applied, pending) migration filenames."""
        async with get_session() as session:
            async with session.begin():
                conn = await session.connection()
                await self._ensure_migration_table(conn)
                applied = await self._get_applied(conn)
                all_migrations = [p.name for p in self._discover_migrations()]
                applied_set = set(applied.keys())
                pending = [f for f in all_migrations if f not in applied_set]
                return list(applied_set), pending


# --------------------------------------------------------------------------- #
# Convenience functions for CLI usage
# --------------------------------------------------------------------------- #
async def migrate() -> None:
    """Apply all pending migrations (CLI shortcut)."""
    migrator = Migrator()
    await migrator.apply_all()


async def status() -> Tuple[List[str], List[str]]:
    """Print migration status (CLI shortcut)."""
    migrator = Migrator()
    applied, pending = await migrator.show_status()
    return applied, pending