import asyncio
import csv
import io
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from followthemoney.statement import Statement
from followthemoney.statement.serialize import CSV_COLUMNS

from cadre import cli as cli_module
from cadre.cli import cli
from cadre.logic import account as account_logic


@pytest.mark.parametrize(
    "args",
    [
        ["account", "create", "--kind", "job", "--name", "x", "--role", "overlord"],
        [
            "account",
            "create",
            "--kind",
            "job",
            "--name",
            "x",
            "--role",
            "admin",
            "--role",
            "overlord",
        ],
        ["account", "roles", "1", "overlord"],
        ["account", "roles", "1", "data-editor", "overlord"],
        ["account", "create", "--kind", "job", "--name", "x", "--role", "anonymous"],
        ["account", "roles", "1", "anonymous"],
    ],
)
def test_account_commands_accept_only_roles_an_account_can_hold(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    monkeypatch.setattr(cli_module, "configure_logging", lambda: None)
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 2
    assert "is not one of" in result.output


def test_a_new_account_is_a_data_viewer_unless_given_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    given: list[Sequence[str]] = []

    async def create(
        conn: Any, kind: Any, name: Any, email: Any, roles: Sequence[str]
    ) -> Any:
        given.append(list(roles))
        return type("Created", (), {"id": 1})(), "cadre_secret"

    def run(func: Callable[[Any], Coroutine[Any, Any, Any]]) -> Any:
        return asyncio.run(func(None))

    monkeypatch.setattr(cli_module, "configure_logging", lambda: None)
    monkeypatch.setattr(account_logic, "create_account", create)
    monkeypatch.setattr(cli_module, "in_transaction", run)
    runner = CliRunner()
    base = ["account", "create", "--kind", "job", "--name", "x"]
    assert runner.invoke(cli, base).exit_code == 0
    assert runner.invoke(cli, [*base, "--role", "data-editor"]).exit_code == 0
    assert given == [["data-viewer"], ["data-editor"]]


def test_account_create_requires_a_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli_module, "configure_logging", lambda: None)
    result = CliRunner().invoke(cli, ["account", "create", "--kind", "job"])
    assert result.exit_code == 2
    assert "Missing option '--name'" in result.output


@pytest.mark.parametrize("to_file", [False, True], ids=["stdout", "path"])
def test_export_writes_statement_csv_to_a_path_or_stdout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, to_file: bool
) -> None:
    async def statements(conn: Any, now: Any) -> AsyncIterator[Statement]:
        yield Statement("ep-person-1", "name", "Person", "Olaf", "everypolitician")

    def run(func: Callable[[Any], Coroutine[Any, Any, Any]]) -> Any:
        return asyncio.run(func(None))

    monkeypatch.setattr(cli_module, "configure_logging", lambda: None)
    monkeypatch.setattr(cli_module, "export_statements", statements)
    monkeypatch.setattr(cli_module, "in_transaction", run)
    path = tmp_path / "export.csv"
    result = CliRunner().invoke(cli, ["export", str(path) if to_file else "-"])
    assert result.exit_code == 0
    written = path.read_text() if to_file else result.output
    reader = csv.DictReader(io.StringIO(written))
    (row,) = reader
    assert reader.fieldnames == CSV_COLUMNS
    assert (row["entity_id"], row["value"]) == ("ep-person-1", "Olaf")
