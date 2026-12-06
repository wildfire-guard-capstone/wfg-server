from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._types import created_at, jsonb_array, jsonb_object, pg_enum
from app.db.models.enums import ItemAxis, ItemCategory, ProposalTrigger, ResponseStage

ITEM_STATES = ("ok", "partial", "failed", "reused")


class Proposal(Base):
    __tablename__ = "proposals"
    __table_args__ = (UniqueConstraint("incident_id", "perimeter_version", "seq"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"))
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id"))
    perimeter_version: Mapped[int] = mapped_column(SmallInteger)
    seq: Mapped[int] = mapped_column(SmallInteger)
    trigger: Mapped[ProposalTrigger] = mapped_column(pg_enum(ProposalTrigger, "proposal_trigger"))
    correction_id: Mapped[int | None] = mapped_column(ForeignKey("situation_corrections.id"))
    judged_stage: Mapped[ResponseStage] = mapped_column(pg_enum(ResponseStage, "response_stage"))
    predicted_stage: Mapped[ResponseStage] = mapped_column(pg_enum(ResponseStage, "response_stage"))
    context: Mapped[dict[str, Any]] = jsonb_object()
    created_at: Mapped[datetime] = created_at()


class ProposalItem(Base):
    __tablename__ = "proposal_items"
    __table_args__ = (
        UniqueConstraint("proposal_id", "item_code"),
        CheckConstraint(f"state IN {ITEM_STATES}", name="item_state"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("proposals.id"))
    axis: Mapped[ItemAxis] = mapped_column(pg_enum(ItemAxis, "item_axis"))
    item_code: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(10), server_default="ok")
    categories: Mapped[list[ItemCategory]] = mapped_column(
        ARRAY(pg_enum(ItemCategory, "item_category"))
    )
    sections: Mapped[list[dict[str, Any]]] = jsonb_array()
    evidence: Mapped[list[dict[str, Any]]] = jsonb_array()
    text: Mapped[str] = mapped_column(Text)
    detail: Mapped[dict[str, Any]] = jsonb_object()
    input_key: Mapped[str | None] = mapped_column(String(16))
