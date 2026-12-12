from datetime import UTC, datetime

import pytest
from structlog.testing import capture_logs

from cadre.authz import Action, Authz, Resource
from cadre.exc import CadreError, Forbidden, Unauthorized
from cadre.model import Account, AccountKind

R = Resource
READ, WRITE, REMOVE = Action.read, Action.write, Action.remove


def caller(*roles: str) -> Account:
    now = datetime.now(UTC)
    return Account(
        id=1,
        kind=AccountKind.job,
        name="caller",
        email=None,
        roles=list(roles),
        disabled=False,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.parametrize(
    ("roles", "resource", "action", "allowed"),
    [
        (None, R.territory, READ, False),
        (None, R.tenure, READ, False),
        (None, R.account, READ, False),
        (None, R.territory, WRITE, False),
        ([], R.person, READ, False),
        (["anonymous"], R.rule, READ, False),
        (["data-viewer"], R.position, READ, True),
        (["data-viewer"], R.rule, READ, True),
        (["data-viewer"], R.account, READ, False),
        (["data-viewer"], R.audit, READ, False),
        (["data-viewer"], R.position, WRITE, False),
        (["admin"], R.account, READ, True),
        (["admin"], R.account, WRITE, True),
        (["admin"], R.audit, READ, True),
        (["admin"], R.tenure, WRITE, True),
        (["admin"], R.person, REMOVE, True),
        (["policy-editor"], R.territory, WRITE, True),
        (["policy-editor"], R.regime, WRITE, True),
        (["policy-editor"], R.rule, WRITE, True),
        (["policy-editor"], R.body_type, WRITE, True),
        (["policy-editor"], R.position_type, WRITE, True),
        (["policy-editor"], R.person, WRITE, False),
        (["policy-editor"], R.territory, READ, False),
        (["data-editor", "data-viewer"], R.person, READ, True),
        (["policy-editor"], R.account, READ, False),
        (["data-editor"], R.person, WRITE, True),
        (["data-editor"], R.position, WRITE, True),
        (["data-editor"], R.body, WRITE, True),
        (["data-editor"], R.tenure, WRITE, True),
        (["data-editor"], R.person, REMOVE, False),
        (["data-editor"], R.audit, READ, False),
        (["data-editor"], R.regime, WRITE, False),
        (["data-editor"], R.territory, WRITE, False),
        (["data-editor", "policy-editor"], R.regime, WRITE, True),
        (["data-editor", "policy-editor"], R.account, WRITE, False),
    ],
)
def test_a_caller_holds_the_permissions_of_its_roles_only(
    roles: list[str] | None, resource: Resource, action: Action, allowed: bool
) -> None:
    account = None if roles is None else caller(*roles)
    assert Authz(account).can(resource, action) is allowed


def test_an_unknown_role_is_ignored_with_a_warning() -> None:
    with capture_logs() as logs:
        authz = Authz(caller("overlord", "data-editor"))
    assert authz.can(R.person, WRITE) and not authz.can(R.regime, WRITE)
    assert [(e["log_level"], e["role"]) for e in logs] == [("warning", "overlord")]


@pytest.mark.parametrize(
    ("account", "error"),
    [
        (None, Unauthorized),
        (caller(), Forbidden),
        (caller("data-editor"), Forbidden),
        (caller("policy-editor"), None),
    ],
    ids=["anonymous", "no-roles", "other-role", "allowed"],
)
def test_require_denies_anonymous_as_401_and_accounts_as_403(
    account: Account | None, error: type[CadreError] | None
) -> None:
    authz = Authz(account)
    if error is None:
        authz.require(R.regime, WRITE)
        return
    with pytest.raises(error) as raised:
        authz.require(R.regime, WRITE)
    assert raised.value.status == {Unauthorized: 401, Forbidden: 403}[error]
