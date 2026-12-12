"""Command line entry point."""

import asyncio
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import TextIO

import click
import uvicorn
from followthemoney.statement.serialize import CSVStatementWriter
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.app import create_app
from cadre.authz import ANONYMOUS, ROLES, VISITOR
from cadre.db import get_engine
from cadre.exc import CadreError
from cadre.logic import account as account_logic
from cadre.logic.export import export_statements
from cadre.logic.reprocess import reprocess as reprocess_logic
from cadre.logs import configure_logging
from cadre.model import AccountKind


@click.group()
def cli() -> None:
    configure_logging()


@cli.command()
@click.option("--host", default=settings.HOST, show_default=True)
@click.option("--port", default=settings.PORT, show_default=True, type=int)
def serve(host: str, port: int) -> None:
    """Run the API server."""
    config = uvicorn.Config(
        create_app(),
        host=host,
        port=port,
        proxy_headers=True,
        log_config=None,
        server_header=False,
    )
    uvicorn.Server(config).run()


@cli.command()
def reprocess() -> None:
    """Fold duplicate tenures, bring statuses up to date and refresh the index."""
    in_transaction(lambda conn: reprocess_logic(conn, datetime.now(UTC)))


@cli.command()
@click.argument("output", default="-")
def export(output: str) -> None:
    """Write the export for today as statement CSV, to a path or to stdout (-)."""
    if output == "-":
        write_export(sys.stdout)
        return
    with open(output, "w", newline="", encoding="utf-8") as fh:
        write_export(fh)


def write_export(fh: TextIO) -> None:
    writer = CSVStatementWriter(fh)

    async def write(conn: AsyncConnection) -> None:
        async for stmt in export_statements(conn, datetime.now(UTC)):
            writer.write(stmt)

    in_transaction(write)
    writer.close()


@cli.group()
def account() -> None:
    """Manage the accounts that author facts, and their secrets."""


def in_transaction[T](func: Callable[[AsyncConnection], Awaitable[T]]) -> T:
    async def run() -> T:
        try:
            async with get_engine().begin() as conn:
                return await func(conn)
        finally:
            await get_engine().dispose()

    try:
        return asyncio.run(run())
    except CadreError as exc:
        raise click.ClickException(exc.detail) from exc


# `anonymous` is what a caller without a token holds, not a role an account can carry.
ROLE = click.Choice(sorted(r for r in ROLES if r != ANONYMOUS))


@account.command("create")
@click.option(
    "--kind", type=click.Choice([k.value for k in AccountKind]), required=True
)
@click.option("--name", required=True, help="A job's name or a person's")
@click.option("--email", default=None)
@click.option(
    "--role",
    "roles",
    type=ROLE,
    multiple=True,
    default=[VISITOR],
    show_default=True,
    help="Repeatable",
)
def create_account(
    kind: str, name: str, email: str | None, roles: tuple[str, ...]
) -> None:
    """Create an account and print its id and its secret, which is shown only once."""
    created, secret = in_transaction(
        lambda conn: account_logic.create_account(
            conn, AccountKind(kind), name, email, roles
        )
    )
    click.echo(f"id: {created.id}")
    click.echo(f"secret: {secret}")


@account.command("rotate")
@click.argument("account_id", type=int)
def rotate_secret(account_id: int) -> None:
    """Replace an account's secret and print the new one; the old one stops working."""
    click.echo(
        in_transaction(lambda conn: account_logic.rotate_secret(conn, account_id))
    )


@account.command("roles")
@click.argument("account_id", type=int)
@click.argument("roles", type=ROLE, nargs=-1, required=True)
def set_roles(account_id: int, roles: tuple[str, ...]) -> None:
    """Replace an account's roles with the ones given."""
    updated = in_transaction(
        lambda conn: account_logic.set_roles(conn, account_id, roles)
    )
    click.echo(f"roles: {', '.join(updated.roles)}")
