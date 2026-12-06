from typing import Any

from geoalchemy2 import WKBElement
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._types import geometry, jsonb_object, pg_enum
from app.db.models.enums import ResourceKind, ResourceStatus


class ResourceBase(Base):
    __tablename__ = "resource_bases"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    org_type: Mapped[str] = mapped_column(String(20))
    geom: Mapped[WKBElement | None] = geometry("POINT", nullable=True)
    coverage_area_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False, server_default=text("'{}'")
    )


class Resource(Base):
    __tablename__ = "resources"
    __table_args__ = (
        CheckConstraint(
            "(status = 'DEPLOYED') = (deployed_incident_id IS NOT NULL)",
            name="deployed_has_incident",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[ResourceKind] = mapped_column(pg_enum(ResourceKind, "resource_kind"))
    name: Mapped[str] = mapped_column(String(50), unique=True)
    base_id: Mapped[int] = mapped_column(ForeignKey("resource_bases.id"))
    status: Mapped[ResourceStatus] = mapped_column(
        pg_enum(ResourceStatus, "resource_status"), server_default=ResourceStatus.AVAILABLE.name
    )
    deployed_incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"))
    attrs: Mapped[dict[str, Any]] = jsonb_object()
