"""Wire shapes of the body type and position type resources."""

from typing import Annotated

from followthemoney.types import registry
from pydantic import AfterValidator, BaseModel, Field

from cadre.model import Role


def check_topic(value: str) -> str:
    if not registry.topic.validate(value):
        raise ValueError(f"Not a FollowTheMoney topic: {value!r}")
    return value


Topic = Annotated[str, AfterValidator(check_topic)]


class BodyTypeWrite(BaseModel):
    label: str = Field(examples=["Central bank"])
    description: str | None = None
    topics: list[Topic] = Field(default=[], examples=[["gov.financial"]])
    examples: list[str] = Field(default=[], examples=[["Bundesbank"]])


class PositionTypeWrite(BaseModel):
    body_type_code: str | None = Field(default=None, examples=["central_bank"])
    role: Role
    label: str = Field(examples=["Central bank board member"])
    description: str | None = None
    topics: list[Topic] = []
    examples: list[str] = []
