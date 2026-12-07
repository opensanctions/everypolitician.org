"""Wire shapes of the body type and position type resources."""

from typing import Annotated

from followthemoney.types import registry
from pydantic import AfterValidator, Field

from cadre.model import BodyType, PositionType, Role
from cadre.shapes.common import WriteModel


def check_topic(value: str) -> str:
    if not registry.topic.validate(value):
        raise ValueError(f"Not a FollowTheMoney topic: {value!r}")
    return value


Topic = Annotated[str, AfterValidator(check_topic)]


class BodyTypeWrite(WriteModel):
    REQUIRED = frozenset({"label"})

    label: str | None = Field(default=None, examples=["Central bank"])
    description: str | None = None
    topics: list[Topic] | None = Field(default=[], examples=[["gov.financial"]])
    examples: list[str] | None = Field(default=[], examples=[["Bundesbank"]])


class PositionTypeWrite(WriteModel):
    REQUIRED = frozenset({"role", "label"})

    body_type_code: str | None = Field(default=None, examples=["central_bank"])
    role: Role | None = None
    label: str | None = Field(default=None, examples=["Central bank board member"])
    description: str | None = None
    topics: list[Topic] | None = Field(default_factory=list)
    examples: list[str] | None = Field(default_factory=list)


class BodyTypeHit(BodyType):
    """A body type as a reconcile query answers it, with its rank."""

    score: float


class PositionTypeHit(PositionType):
    """A position type as a reconcile query answers it, with its rank."""

    score: float
