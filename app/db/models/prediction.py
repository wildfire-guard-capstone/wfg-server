from datetime import datetime
from typing import Any

from geoalchemy2 import WKBElement
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._types import created_at, geometry


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"))
    perimeter_id: Mapped[int] = mapped_column(ForeignKey("fire_perimeters.id"))
    base_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    weather: Mapped[dict[str, Any]] = mapped_column(JSONB)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at()


class PredictionSlice(Base):
    __tablename__ = "prediction_slices"
    __table_args__ = (
        UniqueConstraint("prediction_id", "hour"),
        CheckConstraint("hour BETWEEN 1 AND 8", name="hour_1_to_8"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id"))
    hour: Mapped[int] = mapped_column(SmallInteger)
    geom: Mapped[WKBElement] = geometry("MULTIPOLYGON")
