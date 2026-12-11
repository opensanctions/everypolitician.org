"""Shapes shared by every resource: record references, pages and the error body."""

from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

from cadre.exc import InvalidWrite
from cadre.shapes.audit import AuditWrite
from cadre.shapes.fact import FactsWrite


class RecordRef(BaseModel):
    """A reference to a resource by one of its records: a namespace and a key.

    Every reference in a request body is a record, never an id, so a job addresses
    what it knows by the keys it holds.
    """

    namespace: str = Field(examples=["wikidata"])
    key: str = Field(examples=["Q985"])


class RecordRead(RecordRef):
    model_config = ConfigDict(from_attributes=True)

    created_at: datetime
    updated_at: datetime


class WriteModel(BaseModel):
    """The body of a write, which only changes the fields it gives (JSON Merge Patch).

    A field left out keeps its stored value; a field sent as null goes back to what a
    create would give it. A create needs every field in `REQUIRED`, and no write may
    null one.
    """

    REQUIRED: ClassVar[frozenset[str]] = frozenset()
    # Fields the logic applies itself rather than storing as a column.
    APPLIED: ClassVar[frozenset[str]] = frozenset({"same_as"})

    audit: AuditWrite | None = None

    def given(self, creating: bool) -> dict[str, Any]:
        """Return the fields this write sets, by name, with enums as their values."""
        fields = type(self).model_fields
        names = fields.keys() if creating else self.model_fields_set
        values: dict[str, Any] = {}
        for name in names:
            # The audit block is the write's operation's, never a column.
            if name in self.APPLIED or name == "audit":
                continue
            value = getattr(self, name)
            if value is None:
                if name in self.REQUIRED:
                    msg = f"Field {name!r} is required"
                    raise InvalidWrite(msg, loc=("body", name))
                value = fields[name].get_default(call_default_factory=True)
            if isinstance(value, StrEnum):
                value = value.value
            elif isinstance(value, list):
                value = [v.value if isinstance(v, StrEnum) else v for v in value]
            values[name] = value
        return values


class ResourceWrite(WriteModel):
    """The body of a write to a record-addressed resource."""

    APPLIED = frozenset({"same_as", "facts"})

    same_as: list[RecordRef] = Field(
        default_factory=list,
        description=(
            "Further records to attach to the resource this write addresses. Records "
            "held by several resources merge them first; a merge a rule refuses "
            "rejects the write whole."
        ),
    )
    facts: FactsWrite | None = Field(
        default=None,
        description=(
            "Facts to add to the record this write addresses, never to `same_as`; "
            "the calling account is their author. The block only adds: retiring a "
            "fact is a separate call on the fact routes."
        ),
    )


class MergeWrite(BaseModel):
    """The body of a merge: records of the resources to fold into one.

    The resource with the lowest id survives. The others' records move to it, so their
    facts and the tenure ends that name them follow, and each loser becomes a
    tombstone that redirects to the survivor.
    """

    records: list[RecordRef] = Field(min_length=2)
    audit: AuditWrite | None = None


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
    401: {"model": ErrorResponse, "description": "Missing or invalid bearer token"},
    403: {"model": ErrorResponse, "description": "The account lacks the permission"},
    404: {"model": ErrorResponse, "description": "No such resource or record"},
    409: {"model": ErrorResponse, "description": "Record attached to another resource"},
}
