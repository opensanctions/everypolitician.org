"""Command line entry point."""

import click
import uvicorn

from cadre import settings
from cadre.app import create_app
from cadre.logs import configure_logging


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
