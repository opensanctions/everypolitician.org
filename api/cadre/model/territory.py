from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from cadre.model.base import Base, Timestamped


class Territory(Base, Timestamped):
    """A country, sub-national unit or supranational body that positions belong to."""

    __tablename__ = "territory"

    id: Mapped[int] = mapped_column(primary_key=True)
    # rigour's code where the territory is one of rigour's; finer units have none.
    code: Mapped[str | None] = mapped_column(Text, unique=True)
    label: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(Text)
    is_fixed: Mapped[bool]
    is_country: Mapped[bool]
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("territory.id"), index=True
    )
    status: Mapped[str] = mapped_column(Text)
