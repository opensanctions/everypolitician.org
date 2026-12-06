from datetime import datetime

from sqlalchemy import DateTime, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from cadre.model.base import Base


class Record(Base):
    """One external identifier of one resource, the handle that writes address."""

    __tablename__ = "record"
    __table_args__ = (Index("ix_record_resource_id", "resource", "resource_id"),)

    resource: Mapped[str] = mapped_column(Text, primary_key=True)
    namespace: Mapped[str] = mapped_column(Text, primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    # No foreign key: the table it points into depends on `resource`.
    resource_id: Mapped[int]
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
