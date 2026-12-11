"""Authorization: the roles, the permissions they grant, and the check routes ask for.

A permission is a whole resource and an action. Roles exist only here, as a hard-coded
mapping from slug to permissions; an account names its roles in `account.roles`, read
from the database on every request, and every caller holds the `anonymous` role's
permissions besides its own.

This module is where later rules go: a resource closed to anonymous reads, the roles a
new user gets, or a rule that needs more than a resource and an action. Routes ask for
the plain cases with `requires`; logic takes the injected `Authz` where the resource is
only known after a lookup.
"""

from enum import StrEnum
from typing import Annotated

from fastapi import Depends, params

from cadre.auth import OptionalAccountDep
from cadre.exc import Forbidden, Unauthorized
from cadre.logs import get_logger
from cadre.model import Account

log = get_logger(__name__)


class Resource(StrEnum):
    """A resource a permission covers, named as its table."""

    territory = "territory"
    body_type = "body_type"
    position_type = "position_type"
    regime = "regime"
    rule = "rule"
    body = "body"
    position = "position"
    person = "person"
    tenure = "tenure"
    account = "account"


class Action(StrEnum):
    read = "read"
    # Every change: create, update, delete, merge.
    write = "write"
    # Set or lift a removal decision; only admin holds it (`docs/removal.md`).
    remove = "remove"


Permission = tuple[Resource, Action]


def grant(action: Action, *resources: Resource) -> frozenset[Permission]:
    return frozenset((resource, action) for resource in resources)


ANONYMOUS = "anonymous"
# Every account holds at least one role; one with nothing more holds this.
VISITOR = "visitor"

ROLES: dict[str, frozenset[Permission]] = {
    ANONYMOUS: grant(Action.read, *(r for r in Resource if r != Resource.account)),
    # The same reads as anonymous today, but a role an account can hold: when some
    # reads close to anonymous callers later, a signed-in visitor keeps them.
    VISITOR: grant(Action.read, *(r for r in Resource if r != Resource.account)),
    "admin": frozenset((r, a) for r in Resource for a in Action),
    "policy-editor": grant(
        Action.write,
        Resource.territory,
        Resource.regime,
        Resource.rule,
        Resource.body_type,
        Resource.position_type,
    ),
    "data-editor": grant(
        Action.write,
        Resource.person,
        Resource.position,
        Resource.body,
        Resource.tenure,
    ),
}


def permissions_of(account: Account | None) -> frozenset[Permission]:
    """Return what a caller may do: its roles' permissions and anonymous's."""
    permissions = ROLES[ANONYMOUS]
    if account is None:
        return permissions
    for role in account.roles:
        if role not in ROLES:
            log.warning("Unknown role ignored", account=account.id, role=role)
            continue
        permissions = permissions | ROLES[role]
    return permissions


class Authz:
    """The caller's permissions, asked for a yes or no per resource and action."""

    def __init__(self, account: Account | None) -> None:
        self.account = account
        self.permissions = permissions_of(account)

    def can(self, resource: Resource, action: Action) -> bool:
        return (resource, action) in self.permissions

    def require_territory_write(self, coded: bool) -> None:
        """Require the territory permission, unless the territory is uncoded and the
        caller may write positions.

        Data editors create the finer units, GeoNames or Wikidata ones, that their
        positions sit in; rigour's coded set stays with the policy editors.
        """
        if not coded and self.can(Resource.position, Action.write):
            return
        self.require(Resource.territory, Action.write)

    def require(self, resource: Resource, action: Action) -> None:
        """Raise unless the caller may act: 401 when anonymous, 403 for an account."""
        if self.can(resource, action):
            return
        if self.account is None:
            raise Unauthorized(f"To {action} a {resource} needs a bearer token")
        msg = f"Account {self.account.id} may not {action} a {resource}"
        raise Forbidden(msg)


def get_authz(account: OptionalAccountDep) -> Authz:
    return Authz(account)


AuthzDep = Annotated[Authz, Depends(get_authz)]


def requires(resource: Resource, action: Action) -> params.Depends:
    """Return a route dependency that requires one permission of the caller.

    For routes whose resource is fixed by the path:
    `dependencies=[requires(Resource.territory, Action.write)]`.
    """

    def check(authz: AuthzDep) -> None:
        authz.require(resource, action)

    return params.Depends(check)
