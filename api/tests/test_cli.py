import pytest
from click.testing import CliRunner

from cadre import cli as cli_module
from cadre.cli import cli


@pytest.mark.parametrize(
    "args",
    [
        ["account", "create", "--kind", "job", "--role", "overlord"],
        ["account", "create", "--kind", "job", "--role", "admin", "--role", "overlord"],
        ["account", "roles", "1", "overlord"],
        ["account", "roles", "1", "data-editor", "overlord"],
    ],
)
def test_account_commands_reject_an_unknown_role(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    monkeypatch.setattr(cli_module, "configure_logging", lambda: None)
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 2
    assert "'overlord' is not one of" in result.output
