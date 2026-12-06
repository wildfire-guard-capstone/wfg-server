from datetime import datetime
from typing import Any

from geoalchemy2 import WKBElement
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._types import created_at, geometry, jsonb_object, pg_enum
from app.db.models.enums import IncidentStatus, ResponseStage


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint(
            "reported_by", "idempotency_key", name="incidents_reported_by_idempotency_key_key"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ignition_point: Mapped[WKBElement] = geometry("POINT")
    address: Mapped[str] = mapped_column(String(200))
    admin_area_id: Mapped[int] = mapped_column(ForeignKey("admin_areas.id"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    report_text: Mapped[str | None] = mapped_column(Text)
    reporter_org: Mapped[str | None] = mapped_column(String(100))
    reporter_name: Mapped[str | None] = mapped_column(String(50))
    reporter_phone: Mapped[str] = mapped_column(String(20))
    status: Mapped[IncidentStatus] = mapped_column(
        pg_enum(IncidentStatus, "incident_status"),
        server_default=IncidentStatus.IN_PROGRESS.name,
    )
    current_stage: Mapped[ResponseStage] = mapped_column(
        pg_enum(ResponseStage, "response_stage"), server_default=ResponseStage.INITIAL.name
    )
    situation: Mapped[dict[str, Any]] = jsonb_object()
    reported_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at()
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    request_hash: Mapped[str | None] = mapped_column(String(64))


class IntakeRecord(Base):
    __tablename__ = "intake_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    org_name: Mapped[str] = mapped_column(String(100))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    channel: Mapped[str | None] = mapped_column(String(30))


class FirePerimeter(Base):
    __tablename__ = "fire_perimeters"
    __table_args__ = (
        UniqueConstraint("incident_id", "version_no"),
        CheckConstraint(
            "(version_no = 0 AND GeometryType(geom) = 'POINT')"
            " OR (version_no > 0 AND GeometryType(geom) = 'MULTIPOLYGON')",
            name="v0_point_else_multipolygon",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"))
    version_no: Mapped[int] = mapped_column(Integer)
    geom: Mapped[WKBElement] = geometry()
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reported_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created_at()
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
