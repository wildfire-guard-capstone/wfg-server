from datetime import datetime
from typing import Any

from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.time import KST
from app.db.models import (
    AdminArea,
    FirePerimeter,
    Incident,
    IntakeRecord,
    Prediction,
    Proposal,
)
from app.db.models._types import SRID
from app.db.models.enums import IncidentStatus


def emd_at(session: Session, point: BaseGeometry) -> int:
    area_id = session.scalar(
        text(
            "SELECT id FROM admin_areas WHERE level = 'EMD'"
            " AND ST_Contains(geom, ST_GeomFromText(:wkt, :srid)) LIMIT 1"
        ),
        {"wkt": point.wkt, "srid": SRID},
    )
    if area_id is None:
        raise ValueError("발화 지점이 든 읍면동이 없습니다(바탕 데이터 범위 밖)")
    return area_id


def create_incident(
    session: Session,
    *,
    ignition: Point,
    address: str,
    reported_at: datetime,
    reported_by: int,
    started_at: datetime | None = None,
    reporter_name: str | None = "미상",
    reporter_phone: str = "미상",
    report_text: str | None = None,
    reporter_org: str | None = None,
    situation: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    request_hash: str | None = None,
    intake_records: list[tuple[str, datetime, str | None]] = (),
) -> int:
    point = from_shape(ignition, srid=SRID)
    incident = Incident(
        ignition_point=point,
        address=address,
        admin_area_id=emd_at(session, ignition),
        started_at=started_at,
        reported_at=reported_at,
        reporter_name=reporter_name,
        reporter_phone=reporter_phone,
        report_text=report_text,
        reporter_org=reporter_org,
        situation=situation or {},
        reported_by=reported_by,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
    )
    session.add(incident)
    session.flush()
    session.add(
        FirePerimeter(
            incident_id=incident.id,
            version_no=0,
            geom=point,
            observed_at=started_at or reported_at,
            reported_by=reported_by,
        )
    )
    session.add_all(
        IntakeRecord(incident_id=incident.id, org_name=org, received_at=at, channel=channel)
        for org, at, channel in intake_records
    )
    session.flush()
    return incident.id


def list_intake_records(session: Session, incident_id: int) -> list[IntakeRecord]:
    return list(
        session.scalars(
            select(IntakeRecord)
            .where(IntakeRecord.incident_id == incident_id)
            .order_by(IntakeRecord.received_at, IntakeRecord.id)
        )
    )


def reported_with_key(session: Session, reported_by: int, key: str) -> Incident | None:
    return session.scalar(
        select(Incident).where(Incident.reported_by == reported_by, Incident.idempotency_key == key)
    )


def get_incident(session: Session, incident_id: int) -> Incident:
    incident = session.get(Incident, incident_id)
    if incident is None:
        raise ValueError(f"산불 {incident_id}이 없습니다")
    return incident


def current_perimeter(
    session: Session, incident_id: int, *, before_version: int | None = None
) -> FirePerimeter:
    q = (
        select(FirePerimeter)
        .where(FirePerimeter.incident_id == incident_id, FirePerimeter.corrected_at.is_(None))
        .order_by(FirePerimeter.version_no.desc())
        .limit(1)
    )
    if before_version is not None:
        q = q.where(FirePerimeter.version_no < before_version)
    perimeter = session.scalar(q)
    if perimeter is None:
        raise ValueError(f"산불 {incident_id}에 화선(v0 발화점)이 없습니다")
    return perimeter


def perimeter_shape(session: Session, perimeter_id: int) -> BaseGeometry:
    return to_shape(session.get(FirePerimeter, perimeter_id).geom)


def latest_proposal(
    session: Session, incident_id: int, *, before_prediction: int | None = None
) -> Proposal | None:
    q = select(Proposal).where(Proposal.incident_id == incident_id)
    if before_prediction is not None:
        q = q.where(Proposal.prediction_id < before_prediction)
    return session.scalar(q.order_by(Proposal.id.desc()).limit(1))


def incident_names(session: Session, incident: Incident) -> tuple[str, str]:
    row = session.execute(
        text(
            "SELECT s.name, e.name FROM admin_areas e JOIN admin_areas s ON s.id = e.parent_id"
            " WHERE e.id = :id"
        ),
        {"id": incident.admin_area_id},
    ).one()
    return row[0], row[1]


def incident_name(session: Session, incident: Incident) -> str:
    sigungu, emd = incident_names(session, incident)
    day = (incident.started_at or incident.reported_at).astimezone(KST)
    return f"{sigungu} {emd} 산불 ({day:%Y-%m-%d})"


def parent_of(session: Session, admin_area_id: int) -> int | None:
    return session.scalar(
        text("SELECT parent_id FROM admin_areas WHERE id = :id"), {"id": admin_area_id}
    )


def sigungu_of(session: Session, incident: Incident) -> int | None:
    return parent_of(session, incident.admin_area_id)


def list_incidents(
    session: Session,
    *,
    status: IncidentStatus | None,
    sigungu_id: int | None,
    after: tuple[datetime, int] | None,
    limit: int,
) -> list[Incident]:
    q = select(Incident).order_by(Incident.reported_at.desc(), Incident.id.desc()).limit(limit + 1)
    if status is not None:
        q = q.where(Incident.status == status)
    if sigungu_id is not None:
        emds = select(AdminArea.id).where(AdminArea.parent_id == sigungu_id)
        q = q.where(Incident.admin_area_id.in_(emds))
    if after is not None:
        at, last_id = after
        q = q.where(
            (Incident.reported_at < at) | ((Incident.reported_at == at) & (Incident.id < last_id))
        )
    return list(session.scalars(q))


def add_perimeter(
    session: Session,
    *,
    incident_id: int,
    geom: BaseGeometry,
    observed_at: datetime,
    reported_by: int,
) -> FirePerimeter:
    last = session.scalar(
        select(func.max(FirePerimeter.version_no)).where(FirePerimeter.incident_id == incident_id)
    )
    perimeter = FirePerimeter(
        incident_id=incident_id,
        version_no=(last or 0) + 1,
        geom=from_shape(geom, srid=SRID),
        observed_at=observed_at,
        reported_by=reported_by,
    )
    session.add(perimeter)
    session.flush()
    return perimeter


def list_perimeters(
    session: Session, incident_id: int, *, before_version: int | None, limit: int
) -> list[FirePerimeter]:
    q = (
        select(FirePerimeter)
        .where(FirePerimeter.incident_id == incident_id)
        .order_by(FirePerimeter.version_no.desc())
        .limit(limit + 1)
    )
    if before_version is not None:
        q = q.where(FirePerimeter.version_no < before_version)
    return list(session.scalars(q))


def latest_prediction(session: Session, incident_id: int) -> tuple[int, int] | None:
    row = session.execute(
        select(Prediction.id, FirePerimeter.version_no)
        .join(FirePerimeter, FirePerimeter.id == Prediction.perimeter_id)
        .where(Prediction.incident_id == incident_id)
        .order_by(Prediction.id.desc())
        .limit(1)
    ).first()
    return (row[0], row[1]) if row else None


def situation_revision(session: Session, incident_id: int) -> str:
    correction = latest_correction(session, incident_id)
    return f"rev-{correction[0] if correction else 0}"


def latest_correction(session: Session, incident_id: int) -> tuple[int, datetime] | None:
    row = session.execute(
        text(
            "SELECT id, created_at FROM situation_corrections WHERE incident_id = :i"
            " ORDER BY id DESC LIMIT 1"
        ),
        {"i": incident_id},
    ).first()
    return (row[0], row[1]) if row else None
