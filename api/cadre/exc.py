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
    """A rule refuses the state the call would leave.

    A merge of resources a rule keeps distinct, or an account change that leaves no
    enabled admin.
    """

    status = 409
    type = "conflict"


class Merged(CadreError):
    """The address names a tombstone, a resource merged into another.

    The app answers a GET with a redirect to the survivor and other methods with the
    status here.
    """

    status = 409
    type = "merged"

    def __init__(self, resource: str, survivor_id: int) -> None:
        noun = resource.replace("_", " ")
        super().__init__(f"This {noun} was merged into {noun} {survivor_id}")
        self.resource = resource
        self.survivor_id = survivor_id
