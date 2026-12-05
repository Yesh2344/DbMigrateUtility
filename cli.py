"""Command‑line interface powered by Typer."""

from __future__ import annotations

import asyncio
import sys
from typing import List

import typer

from migration import migrate, status
from utils import get_logger

logger = get_logger(__name__)

app = typer.Typer(help="DbMigrateUtility – simple database migration CLI.")


@app.command()
def up() -> None:
    """Apply all pending migrations."""
    logger.info("Running migrations...")
    try:
        asyncio.run(migrate())
        logger.success("All migrations applied successfully.")
    except Exception as exc:
        logger.error("Migration failed: {}", exc)
        sys.exit(1)


@app.command()
def show() -> None:
    """Show applied and pending migrations."""
    logger.info("Fetching migration status...")
    try:
        applied, pending = asyncio.run(status())
        typer.secho("\n✅ Applied migrations:", fg=typer.colors.GREEN, bold=True)
        for name in applied:
            typer.echo(f"  - {name}")
        typer.secho("\n❌ Pending migrations:", fg=typer.colors.RED, bold=True)
        for name in pending:
            typer.echo(f"  - {name}")
    except Exception as exc:
        logger.error("Failed to retrieve status: {}", exc)
        sys.exit(1)


def main() -> None:
    app()


if __name__ == "__main__":
    main()