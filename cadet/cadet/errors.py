"""The client's exceptions: one class per status the API answers with."""

from httpx2 import Response
from pydantic import BaseModel, ValidationError


class ErrorItem(BaseModel):
    """One field-level issue, in the `loc`/`msg`/`type` convention FastAPI uses."""

    loc: list[str | int]
    msg: str
    type: str


class ErrorBody(BaseModel):
    detail: str
    errors: list[ErrorItem] = []


class CadreError(Exception):
    """A non-2xx answer from the API, carrying its error body.

    `detail` is the API's one-sentence reason. `errors` names the request fields
    concerned, each `loc` in FastAPI's convention (`["body", "same_as", 0]`,
    `["query", "limit"]`), and is empty when none can be named. The subclasses fix
    the status a caller may want to branch on; anything else, a proxy's 502 among
    them, is raised as this class.
    """

    def __init__(self, response: Response, detail: str, errors: list[ErrorItem]):
        self.status = response.status_code
        self.method = response.request.method
        self.path = response.request.url.path
        self.detail = detail
        self.errors = errors
        super().__init__(str(self))

    def __str__(self) -> str:
        text = f"{self.status} {self.method} {self.path}: {self.detail}"
        for error in self.errors:
            loc = ".".join(str(part) for part in error.loc)
            text += f"\n  {loc}: {error.msg}"
        return text


class InvalidWrite(CadreError):
    """400: a request the API will not apply, malformed or breaking an integrity rule.

    A code already in use, a territory as its own parent, a required field sent as
    null, a key that fails the format check, a delete while a row still refers to the
    resource.
    """


class Unauthorized(CadreError):
    """401: the call needs an account and the bearer token is missing or not valid."""


class Forbidden(CadreError):
    """403: the account's roles do not permit the call."""


class NotFound(CadreError):
    """404: an address nothing matches, including a reference in a write body.

    A list filter never answers this; a code nothing holds is an empty page.
    """


class Conflict(CadreError):
    """409: a merge a rule refuses, or a write that addresses a merged-away resource.

    Calls by record key never reach a merged-away resource, since its records moved to
    the survivor; only calls by id do.
    """


def error_class(status: int) -> type[CadreError]:
    match status:
        case 400:
            return InvalidWrite
        case 401:
            return Unauthorized
        case 403:
            return Forbidden
        case 404:
            return NotFound
        case 409:
            return Conflict
        case _:
            return CadreError


def raise_for_response(response: Response) -> None:
    """Raise the error for a non-2xx response, parsing the API's error body.

    A body that is not the API's shape, such as a proxy's HTML page, becomes the
    `detail` as text.
    """
    if response.is_success:
        return
    try:
        body = ErrorBody.model_validate_json(response.content)
    except ValidationError:
        body = ErrorBody(detail=response.text)
    raise error_class(response.status_code)(response, body.detail, body.errors)
