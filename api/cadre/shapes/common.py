"""Shapes shared by every resource: record references, pages and the error body."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RecordRef(BaseModel):
    """A reference to a resource by one of its records: a namespace and a key."""

    namespace: str = Field(examples=["wikidata"])
    key: str = Field(examples=["Q985"])


class RecordRead(RecordRef):
    model_config = ConfigDict(from_attributes=True)

    created_at: datetime
    updated_at: datetime


class Page[T](BaseModel):
    """One page of a listing."""

    results: list[T]
    total: int
    limit: int
    offset: int


class ErrorItem(BaseModel):
    """One field-level issue, in the `loc`/`msg`/`type` convention FastAPI uses."""

    loc: list[str | int]
    msg: str
    type: str


class ErrorResponse(BaseModel):
    """The body of every non-2xx response."""

    detail: str
    errors: list[ErrorItem] = []


# OpenAPI `responses` entry shared by every route.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {
        "model": ErrorResponse,
        "description": "Malformed or integrity-violating request",
    },
    404: {"model": ErrorResponse, "description": "No such resource or record"},
    409: {"model": ErrorResponse, "description": "Record attached to another resource"},
}
