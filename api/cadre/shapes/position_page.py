"""Wire shapes of position pages."""

from datetime import datetime

from pydantic import Field

from cadre.model import PageStatus
from cadre.shapes.common import WriteModel


class PositionPageWrite(WriteModel):
    """A URL that may describe the position the write addresses."""

    APPLIED = frozenset({"url"})

    # The position and the URL address the page, so every write names the URL.
    url: str = Field(examples=["https://de.wikipedia.org/wiki/Bundeskanzler"])
    status: PageStatus | None = PageStatus.candidate
    method: str | None = Field(default=None, examples=["wikipedia reference"])
    read_at: datetime | None = None
