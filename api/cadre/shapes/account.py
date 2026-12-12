"""Wire shapes of the account resource, which only admin reads and writes."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from cadre.authz import ROLES
from cadre.model import Account
from cadre.model.account import DATA_VIEWER
from cadre.shapes.audit import AuditWrite


def check_role(value: str) -> str:
    if value not in ROLES:
        raise ValueError(f"Not a role: {value!r}")
    return value


Roles = Annotated[list[Annotated[str, AfterValidator(check_role)]], Field(min_length=1)]


class AccountCreate(BaseModel):
    """A new job account; users get theirs on first sign-in."""

    name: str = Field(min_length=1, examples=["mysociety-ep"])
    roles: Roles = Field(default_factory=lambda: [DATA_VIEWER])
    audit: AuditWrite | None = None


class AccountWrite(BaseModel):
    """A change to an account: its roles, or whether it is disabled.

    A field left out keeps its value. Refused with 409 when it would leave no enabled
    admin.
    """

    roles: Roles | None = None
    disabled: bool | None = None
    audit: AuditWrite | None = None


class AccountCreated(Account):
    """A new job account and its secret, which is shown only this once."""

    secret: str


class AccountSecret(BaseModel):
    """A job account's new secret, shown only this once; the old one stops working."""

    secret: str
