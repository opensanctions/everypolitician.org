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

TOPICS_DESCRIPTION = (
    "The FollowTheMoney topics the export derives for what is aligned to the type."
)
EXAMPLES_DESCRIPTION = (
    "Names of instances, indexed for reconcile beside the labels of what is aligned "
    "to the type."
)


class BodyTypeWrite(WriteModel):
    """A kind of body, which bodies are aligned to: a central bank, a legislature."""

    REQUIRED = frozenset({"label"})

    label: str | None = Field(default=None, examples=["Central bank"])
    description: str | None = None
    topics: list[Topic] | None = Field(
        default=[], examples=[["gov.financial"]], description=TOPICS_DESCRIPTION
    )
    examples: list[str] | None = Field(
        default=[], examples=[["Bundesbank"]], description=EXAMPLES_DESCRIPTION
    )


class PositionTypeWrite(WriteModel):
    """A kind of position, which positions are aligned to and regime rules name."""

    REQUIRED = frozenset({"role", "label"})

    body_type_code: str | None = Field(
        default=None,
        examples=["central_bank"],
        description="The kind of body the type's positions sit in, if any.",
    )
    role: Role | None = None
    label: str | None = Field(default=None, examples=["Central bank board member"])
    description: str | None = None
    topics: list[Topic] | None = Field(
        default_factory=list, description=TOPICS_DESCRIPTION
    )
    examples: list[str] | None = Field(
        default_factory=list, description=EXAMPLES_DESCRIPTION
    )


class BodyTypeHit(BodyType):
    """A body type as a reconcile query answers it, with its rank."""

    score: float


class PositionTypeHit(PositionType):
    """A position type as a reconcile query answers it, with its rank."""

    score: float
