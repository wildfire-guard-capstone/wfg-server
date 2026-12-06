from datetime import date
from typing import Any

from geoalchemy2 import WKBElement
from sqlalchemy import (
    CHAR,
    BigInteger,
    Date,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._types import geometry, jsonb_object, pg_enum
from app.db.models.enums import AdminLevel, FacilityType


class AdminArea(Base):
    __tablename__ = "admin_areas"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    level: Mapped[AdminLevel] = mapped_column(pg_enum(AdminLevel, "admin_level"))
    code: Mapped[str] = mapped_column(CHAR(10), unique=True)
    name: Mapped[str] = mapped_column(String(50))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("admin_areas.id"))
    neighbor_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False, server_default=text("'{}'")
    )
    geom: Mapped[WKBElement] = geometry("MULTIPOLYGON")


class Village(Base):
    __tablename__ = "villages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(CHAR(10), unique=True)
    admin_area_id: Mapped[int] = mapped_column(ForeignKey("admin_areas.id"))
    name: Mapped[str] = mapped_column(String(50))
    geom: Mapped[WKBElement] = geometry("MULTIPOLYGON")
    label_point: Mapped[WKBElement] = geometry("POINT")
    population: Mapped[int] = mapped_column(Integer)
    population_month: Mapped[date] = mapped_column(Date)
    pop65_est: Mapped[int | None] = mapped_column(Integer)
    pop0_14_est: Mapped[int | None] = mapped_column(Integer)
    houses_est: Mapped[int | None] = mapped_column(Integer)


class AdminVillage(Base):
    __tablename__ = "admin_villages"
    __table_args__ = (UniqueConstraint("village_id", "name"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    village_id: Mapped[int] = mapped_column(ForeignKey("villages.id"))
    name: Mapped[str] = mapped_column(String(50))
    seq: Mapped[int] = mapped_column(SmallInteger)
    hall_name: Mapped[str | None] = mapped_column(String(100))
    hall_point: Mapped[WKBElement | None] = geometry("POINT", nullable=True)
    hall_source: Mapped[str | None] = mapped_column(String(200))
    geom: Mapped[WKBElement | None] = geometry("MULTIPOLYGON", nullable=True)
    houses_est: Mapped[int | None] = mapped_column(Integer)
    attrs: Mapped[dict[str, Any]] = jsonb_object()


class Facility(Base):
    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    type: Mapped[FacilityType] = mapped_column(pg_enum(FacilityType, "facility_type"))
    subtype: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(100))
    capacity: Mapped[int | None] = mapped_column(Integer)
    capacity_unit: Mapped[str | None] = mapped_column(String(10))
    address: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(20))
    village_id: Mapped[int | None] = mapped_column(ForeignKey("villages.id"))
    sigungu_id: Mapped[int] = mapped_column(ForeignKey("admin_areas.id"))
    geom: Mapped[WKBElement] = geometry()
    attrs: Mapped[dict[str, Any]] = jsonb_object()


class MapFeature(Base):
    __tablename__ = "map_features"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str | None] = mapped_column(String(100))
    geom: Mapped[WKBElement] = geometry()
    attrs: Mapped[dict[str, Any]] = jsonb_object()
