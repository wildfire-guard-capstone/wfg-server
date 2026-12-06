from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from geoalchemy2.shape import to_shape
from pyproj import Transformer
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from sqlalchemy.orm import Session

from app.core.time import KST
from app.db.models import Incident
from app.repositories import base_data, incidents, predictions
from rules.context import Inputs
from rules.core.places import Deployed
from rules.core.stage import Stage
from rules.core.villages import Village, VillageField

AREA_BUFFER_M = 20_000

DEPLOYED_LABELS = {
    "helicopter": {
        "forest": "산림청",
        "local": "지자체",
        "fire": "소방",
        "military": "군",
        "police": "경찰",
        "unknown": "미상",
    },
    "crew": {
        "special_crew": "진화대",
        "forest_officials": "공무원",
        "fire": "소방",
        "military": "군",
        "police": "경찰",
        "other": "기타",
    },
    "vehicle": {"forest_vehicle": "지휘·진화차", "fire_truck": "소방차", "other": "기타"},
}
UNSPECIFIED = {"helicopter": "unknown", "crew": "other", "vehicle": "other"}
VILLAGE_FIELDS = ("evac_order", "evacuated", "pre_evac_done", "alert_at", "reported_at")
_TO_WGS84 = Transformer.from_crs(5179, 4326, always_xy=True)


def kst(t: datetime) -> datetime:
    return t.astimezone(KST).replace(tzinfo=None) if t.tzinfo else t


def site_of(point: BaseGeometry) -> tuple[float, float]:
    lon, lat = _TO_WGS84.transform(point.x, point.y)
    return lat, lon


def hourly_wind(weather: Mapping[str, Any]) -> tuple[dict[int, float], dict[int, float]]:
    speed, direction = {}, {}
    for i, h in enumerate(weather.get("hours", [])):
        if h.get("wind_speed") is not None:
            speed[i] = float(h["wind_speed"])
        if h.get("wind_dir") is not None:
            direction[i] = float(h["wind_dir"])
    return speed, direction


def village_fields(situation: Mapping[str, Any]) -> dict[int, VillageField]:
    return {
        int(vid): VillageField(**{k: v for k, v in values.items() if k in VILLAGE_FIELDS})
        for vid, values in situation.get("villages", {}).items()
    }


def deployed_of(situation: Mapping[str, Any]) -> Deployed | None:
    d = situation.get("deployed")
    if d is None:
        return None
    out = {}
    for group, labels in DEPLOYED_LABELS.items():
        values = {k: int(v) for k, v in d.get(group, {}).items() if k != "total"}
        unknown = set(values) - set(labels)
        if unknown:
            raise ValueError(f"situation.deployed.{group}에 모르는 키: {sorted(unknown)}")
        rest = int(d.get(group, {}).get("total", 0)) - sum(values.values())
        if rest > 0:
            values[UNSPECIFIED[group]] = values.get(UNSPECIFIED[group], 0) + rest
        out[group] = {labels[k]: v for k, v in values.items()}
    return Deployed(**out, reported_at=d.get("reported_at"))


def prev_alerts_of(context: Mapping[str, Any]) -> tuple[tuple[str, str, str], ...]:
    areas = context.get("alerts", {}).get("areas", [])
    return tuple((a["sigungu"], a["emd"], a["level"]) for a in areas)


def incident_info(session: Session, incident: Incident) -> dict[str, Any]:
    sigungu, emd = incidents.incident_names(session, incident)
    started = kst(incident.started_at) if incident.started_at else None
    reported = kst(incident.reported_at)
    return {
        "name": incidents.incident_name(session, incident),
        "sigungu": sigungu,
        "emd": emd,
        "address": incident.address,
        "started_at": f"{started:%Y-%m-%d %H:%M}" if started else None,
        "reported_at": f"{reported:%Y-%m-%d %H:%M}",
        "status": incident.status.value,
    }


def house_area(p8: BaseGeometry, villages: Sequence[Village]) -> BaseGeometry:
    return unary_union([p8, *(v.geom for v in villages if v.geom.intersects(p8))])


def build_inputs(
    session: Session,
    *,
    incident_id: int,
    reader: str,
    prediction_id: int | None = None,
    generated_at: datetime | None = None,
) -> tuple[Inputs, dict[str, Any]]:
    incident = incidents.get_incident(session, incident_id)
    pid = prediction_id or predictions.latest_prediction_id(session, incident_id)
    if pid is None:
        raise ValueError(f"산불 {incident_id}에 예측이 없습니다(예측부터 만들어야 함)")
    pred = predictions.get_prediction(session, pid)
    if pred.incident_id != incident_id:
        raise ValueError(f"예측 {pid}은 산불 {incident_id}의 예측이 아닙니다")
    ranges = [incidents.perimeter_shape(session, pred.perimeter_id), *pred.slices]
    area = ranges[-1].buffer(AREA_BUFFER_M)
    sido, sigungu = base_data.regions(session, area)
    places = base_data.facilities(session, area)
    villages = base_data.villages(session, area)
    features = base_data.map_features(session, area, house_area=house_area(ranges[-1], villages))
    wind_ms, wind_deg = hourly_wind(pred.weather)
    first = (pred.weather.get("hours") or [{}])[0]
    prev = incidents.latest_proposal(session, incident_id, before_prediction=pid)
    ignition = to_shape(incident.ignition_point)
    inputs = Inputs(
        base_at=kst(pred.base_at),
        generated_at=kst(generated_at or datetime.now(KST)),
        reader=reader,
        prev_stage=Stage[prev.judged_stage.name] if prev else None,
        ranges=ranges,
        ignition=ignition,
        wind_ms=wind_ms,
        wind_deg=wind_deg,
        temp_c=first.get("temp"),
        rh_pct=first.get("humidity"),
        site=site_of(ignition),
        sido=sido,
        sigungu=sigungu,
        neighbors=base_data.neighbors(session, area),
        villages=villages,
        admin_villages=base_data.admin_villages(session, [v.id for v in villages]),
        field=village_fields(incident.situation),
        deployed=deployed_of(incident.situation),
        bases=base_data.bases(session, incident_id),
        prev_alerts=prev_alerts_of(prev.context) if prev else (),
        **places,
        **features,
    )
    return inputs, incident_info(session, incident)
