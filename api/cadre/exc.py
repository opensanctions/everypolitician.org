"""The application's exceptions. Logic raises them; the app factory maps them to HTTP."""

from collections.abc import Sequence

Loc = Sequence[str | int]


class CadreError(Exception):
    """Base of the application's errors, each subclass fixing an HTTP status and type.

    `loc` names the request field the error is about, in FastAPI's `loc` convention
    (`("body", "parent")`), when there is one.
    """

    status = 500
    type = "error"

    def __init__(self, detail: str, loc: Loc | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.loc = tuple(loc) if loc is not None else None


class InvalidWrite(CadreError):
    """The request is well-formed but breaks an integrity rule."""

    status = 400
    type = "invalid"


class Unauthorized(CadreError):
    """The call needs an account, and its bearer token is missing or not valid."""

    status = 401
    type = "unauthorized"


class Forbidden(CadreError):
    """The calling account lacks the permission the call needs."""

    status = 403
    type = "forbidden"


class NotFound(CadreError):
    """No resource or record matches the address."""

    status = 404
    type = "not_found"


class Conflict(CadreError):
    """The write collides with a record attached to another resource."""

    status = 409
    type = "conflict"
