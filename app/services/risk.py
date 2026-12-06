import logging
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import shapely
from geoalchemy2.shape import to_shape
from shapely import wkb
from shapely.geometry.base import BaseGeometry
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import FirePerimeter, Prediction, PredictionSlice
from app.db.models._types import SRID
from app.repositories import base_data
from app.services.weather import SURFACE
from risk import compute as calc
from risk import grid as grid_mod
from risk.criteria import HOUSE_RADIUS_M, STATIC_KEYS
from risk.grid import StaticGrid
from risk.weather import HOURS, RAIN_HOURS, dead_fuel_moisture

log = logging.getLogger(__name__)

METHOD_VERSION = "risk-3"
P5 = 5

FACTORS: list[tuple[str, str, str, float]] = [
    ("slope_up", "경사도", "terrain", 0.11),
    ("aspect", "사면방향", "terrain", 0.06),
    ("elevation", "고도", "terrain", 0.02),
    ("water_distance", "수계와의 거리", "terrain", 0.02),
    ("fuel_load", "산림밀도/연료량", "fuel", 0.05),
    ("forest_type", "수종종류", "fuel", 0.04),
    ("surface_fuel_depth", "지표면 연료깊이", "fuel", 0.04),
    ("stand_age", "평균수령", "fuel", 0.02),
    ("canopy_height", "수관높이", "fuel", 0.02),
    ("canopy_cover", "수관피복률", "fuel", 0.02),
    ("wind_speed", "풍속", "weather", 0.10),
    ("humidity", "상대습도", "weather", 0.07),
    ("temperature", "기온", "weather", 0.05),
    ("precipitation", "강수량", "weather", 0.04),
    ("ground_temperature", "지면온도", "weather", 0.04),
    ("precipitation_7d", "7일 누적 강수량", "weather", 0.03),
    ("pressure", "기압", "weather", 0.02),
    ("fuel_moisture", "수분함량", "fuel", 0.06),
    ("vulnerable_population", "취약계층 수", "infrastructure", 0.04),
    ("fire_station_distance", "소방서와의 거리", "infrastructure", 0.03),
    ("fire_area", "산불 규모(P5 면적)", "scale", 0.15),
    ("houses_nearby", "주변 주택 수(P5 + 1 km)", "exposure", 0.05),
]
AXES = ("terrain", "fuel", "weather", "infrastructure", "scale", "exposure")
HAZARD_AXES = ("terrain", "fuel", "weather", "scale")
EXPOSURE_AXES = ("infrastructure", "exposure")

KEY_OF = {
    "slope_up": "slope",
    "aspect": "aspect",
    "elevation": "elevation",
    "water_distance": "water_dist",
    "fuel_load": "fuel_load",
    "forest_type": "fuel_type",
    "surface_fuel_depth": "fuel_depth",
    "stand_age": "stand_age",
    "canopy_height": "canopy_height",
    "canopy_cover": "canopy_cover",
    "wind_speed": "wind",
    "humidity": "humidity",
    "temperature": "temp",
    "precipitation": "precip",
    "ground_temperature": "ground_temp",
    "precipitation_7d": "rain_7d",
    "pressure": "pressure",
    "fuel_moisture": "moisture",
    "vulnerable_population": "vulnerable",
    "fire_station_distance": "station_dist",
    "fire_area": "area",
    "houses_nearby": "houses_1km",
}

FROM_FORECAST = {"temp": "temp", "humidity": "humidity", "wind": "wind_speed", "precip": "precip"}

NO_GRID = "지형 · 연료 지역 격자 없음(설정 RISK_GRID_DIR)"
OUT_OF_GRID = "P5가 지역 격자 밖이거나 그 칸에 값이 없음"
FIXED_WEATHER = "기상 원천이 고정 시험값(설정 WEATHER=fixed)"
NO_SURFACE = "예측할 때 받아 둔 지상관측(ASOS)이 없음"
SURFACE_KEYS = ("pressure", "ground_temp", "rain_7d")
MISSING_REASON = {
    **dict.fromkeys(SURFACE_KEYS, NO_SURFACE),
    "vulnerable": "P5와 겹친 리에 연령별 추정 인구가 없음",
    "station_dist": "가까운 시군에 소방 시설 자료가 없음",
    "houses_1km": "P5 + 1 km 안 주택 점 자료가 없음",
}
GAP_IN_FORECAST = "예측 기상에 0 ~ 5시간 중 빈 시각이 있음"


@dataclass(frozen=True)
class FactorGrade:
    code: str
    raw_value: float | str | None
    grade: float | None
    reason: str | None
    source: str | None
    value_at: datetime | None


def forecast_inputs(weather: dict[str, Any]) -> dict[str, dict[int, float | None]]:
    hours = weather.get("hours") or []

    def at(i: int, name: str) -> float | None:
        if i < len(hours) and hours[i].get(name) is not None:
            return float(hours[i][name])
        return None

    out = {k: {h: at(h, name) for h in HOURS} for k, name in FROM_FORECAST.items() if k != "precip"}
    out["precip"] = {h: at(h, "precip") for h in RAIN_HOURS}
    return out


def moisture_inputs(weather: dict[str, Any]) -> tuple[dict[int, float], bool]:
    hours = (weather.get("hours") or [])[: len(HOURS)]
    if len(hours) < len(HOURS):
        return {}, False
    used = [h.get("fuel_moisture_1h") for h in hours]
    if all(v is not None for v in used):
        return dict(zip(HOURS, map(float, used), strict=True)), True
    keys = ("temp", "humidity", "precip")
    if any(h.get(k) is None for h in hours for k in keys):
        return {}, False
    series = ([float(h[k]) for h in hours] for k in keys)
    return dict(zip(HOURS, dead_fuel_moisture(*series), strict=True)), False


def weather_inputs(weather: dict[str, Any]) -> tuple[dict[str, dict], float | None]:
    seen = weather.get(SURFACE) or {}
    out: dict[str, dict] = forecast_inputs(weather) | {"moisture": moisture_inputs(weather)[0]}
    for k in ("pressure", "ground_temp"):
        out[k] = dict.fromkeys(HOURS, float(seen[k])) if seen.get(k) is not None else {}
    rain = seen.get("rain_7d")
    return out, float(rain) if rain is not None else None


def static_grid(
    bounds: tuple[float, float, float, float],
) -> tuple[StaticGrid | None, str | None]:
    folder = get_settings().risk_grid_dir
    if not folder:
        return None, NO_GRID
    folder = Path(folder)
    if not (folder / "meta.json").exists():
        return None, f"{NO_GRID} — {folder}에 파일이 없음"
    try:
        sg = grid_mod.load(folder, bounds=bounds)
    except Exception as exc:  # noqa: BLE001
        log.exception("위험도 지역 격자를 읽지 못함: %s", folder)
        return None, f"지역 격자를 읽지 못함({type(exc).__name__})"
    return (sg, None) if sg is not None else (None, OUT_OF_GRID)


def vulnerable_zones(session: Session, area: BaseGeometry) -> list[tuple[BaseGeometry, float]]:
    rows = session.execute(
        text(
            "SELECT ST_AsBinary(geom), pop65_est, pop0_14_est FROM villages"
            f" WHERE {base_data.IN_AREA.format(col='geom')}"
            " AND (pop65_est IS NOT NULL OR pop0_14_est IS NOT NULL) ORDER BY id"
        ),
        {"wkt": area.wkt, "srid": SRID},
    ).all()
    return [(wkb.loads(bytes(g)), float((a or 0) + (b or 0))) for g, a, b in rows]


def house_points(session: Session, bounds: tuple[float, float, float, float]) -> np.ndarray:
    rows = session.execute(
        text(
            "SELECT ST_X(geom), ST_Y(geom) FROM map_features WHERE kind = 'house'"
            " AND geom && ST_MakeEnvelope(:x0, :y0, :x1, :y1, :srid)"
        ),
        {"x0": bounds[0], "y0": bounds[1], "x1": bounds[2], "y1": bounds[3], "srid": SRID},
    ).all()
    return np.asarray(rows, dtype="float64").reshape(-1, 2)


def with_houses(zones: list[tuple[BaseGeometry, float]], houses_xy: np.ndarray) -> list[tuple]:
    out: list[tuple] = []
    for geom, n in zones:
        inside = (
            houses_xy[shapely.contains_xy(geom, houses_xy[:, 0], houses_xy[:, 1])]
            if len(houses_xy)
            else houses_xy
        )
        out.append((geom, n, inside) if len(inside) else (geom, n))
    return out


EXPOSURE_RADIUS_M = HOUSE_RADIUS_M


def build_inputs(session: Session, prediction: Prediction) -> tuple[calc.RiskInputs, str | None]:
    p5 = to_shape(
        session.scalar(
            select(PredictionSlice.geom).where(
                PredictionSlice.prediction_id == prediction.id, PredictionSlice.hour == P5
            )
        )
    )
    static, grid_reason = static_grid(p5.bounds)
    scope = p5.buffer(EXPOSURE_RADIUS_M)
    zones = vulnerable_zones(session, scope)
    x0, y0, x1, y1 = scope.bounds
    for g, _ in zones:
        gx0, gy0, gx1, gy1 = g.bounds
        x0, y0, x1, y1 = min(x0, gx0), min(y0, gy0), max(x1, gx1), max(y1, gy1)
    houses_xy = house_points(session, (x0, y0, x1, y1))
    perimeter = to_shape(session.get(FirePerimeter, prediction.perimeter_id).geom)
    stations = base_data.facilities(session, perimeter)["fire_stations"]
    nearest = min(stations, key=lambda s: perimeter.distance(s.geom), default=None)
    wsrc = (prediction.weather or {}).get("source") or "미상"
    sources = {k: f"예측 기상({wsrc})" for k in FROM_FORECAST}
    weather, rain_7d = weather_inputs(prediction.weather or {})
    sources["moisture"] = (
        "ELMFIRE 입력 1시간 연료 수분(발화점 칸)"
        if moisture_inputs(prediction.weather or {})[1]
        else f"예측 기상({wsrc})의 기온 · 습도 · 강수로 계산"
    )
    if seen := (prediction.weather or {}).get(SURFACE):
        sources |= dict.fromkeys(SURFACE_KEYS, f"기상청 ASOS {seen.get('station')} 관측")
    sources["vulnerable"] = "리별 65세 이상 + 0 ~ 14세 추정(villages) × 리 안 주택 비율"
    sources["houses"] = "주택 점(map_features)"
    if nearest is not None:
        sources["station_dist"] = f"소방 시설(facilities) — {nearest.name}"
    if static is not None:
        sources |= {k: f"지역 격자 {static.meta.get('region') or ''}".strip() for k in STATIC_KEYS}
    inputs = calc.RiskInputs(
        p5=p5,
        perimeter=perimeter,
        static=static,
        weather=weather,
        rain_7d=rain_7d,
        zones=with_houses(zones, houses_xy),
        stations=[s.geom for s in stations],
        sources=sources,
        houses_xy=houses_xy if len(houses_xy) else None,
        exposure_radius_m=EXPOSURE_RADIUS_M,
        combine="sqrt_hx",
    )
    return inputs, grid_reason


def _missing_reason(key: str, grid_reason: str | None) -> str:
    if key in STATIC_KEYS:
        return grid_reason or OUT_OF_GRID
    if key in FROM_FORECAST or key == "moisture":
        return GAP_IN_FORECAST
    return MISSING_REASON.get(key, "자료 없음")


def _raw(f: calc.Factor) -> float | str | None:
    if f.value is not None:
        return round(float(f.value), 3)
    return f.detail or None


def to_grades(
    res: calc.RiskResult,
    *,
    base_at: datetime | None,
    weather_source: str | None,
    grid_reason: str | None,
    surface_at: datetime | None = None,
) -> list[FactorGrade]:
    by_key = {f.key: f for f in res.factors}
    out = []
    for code, *_ in FACTORS:
        key = KEY_OF[code]
        f = by_key[key]
        if f.grade is None:
            out.append(FactorGrade(code, None, None, _missing_reason(key, grid_reason), None, None))
            continue
        timed = key in FROM_FORECAST or key == "moisture"
        reason = FIXED_WEATHER if timed and weather_source == "FIXED" else None
        out.append(
            FactorGrade(
                code,
                _raw(f),
                round(float(f.grade), 2),
                reason,
                f.source or None,
                (surface_at or base_at) if key in SURFACE_KEYS else (base_at if timed else None),
            )
        )
    return out


def grade_factors(session: Session, prediction: Prediction) -> list[FactorGrade]:
    inputs, grid_reason = build_inputs(session, prediction)
    res = calc.compute_risk(inputs)
    seen_at = ((prediction.weather or {}).get(SURFACE) or {}).get("at")
    return to_grades(
        res,
        base_at=prediction.base_at,
        weather_source=(prediction.weather or {}).get("source"),
        grid_reason=grid_reason,
        surface_at=datetime.fromisoformat(seen_at) if seen_at else None,
    )


def _mean(part: list[tuple[float, float]]) -> float | None:
    w = sum(x for x, _ in part)
    return sum(x * y for x, y in part) / w if w else None


def aggregate(grades: list[FactorGrade]) -> dict[str, Any]:
    by_code = {g.code: g for g in grades}
    included = [(f, by_code[f[0]]) for f in FACTORS if by_code[f[0]].grade is not None]
    wsum = sum(f[3] for f, _ in included)
    group_w = {
        name: sum(f[3] for f, _ in included if f[2] in axs)
        for name, axs in (("H", HAZARD_AXES), ("X", EXPOSURE_AXES))
    }
    hazard = _mean([(f[3], g.grade) for f, g in included if f[2] in HAZARD_AXES])
    exposure = _mean([(f[3], g.grade) for f, g in included if f[2] in EXPOSURE_AXES])
    if hazard is None:
        score = None
    elif exposure is None:
        score = hazard
    else:
        score = math.sqrt(hazard * exposure)
    axes = {
        axis: (round(m, 2) if (m := _mean([(f[3], g.grade) for f, g in included if f[2] == axis]))
               is not None else None)
        for axis in AXES
    }  # fmt: skip
    factors = []
    for code, name, axis, weight in FACTORS:
        g = by_code[code]
        gw = group_w["H" if axis in HAZARD_AXES else "X"]
        contribution = weight * g.grade / gw if (g.grade is not None and gw) else None
        factors.append(
            {
                "code": code,
                "name": name,
                "axis": axis,
                "raw_value": g.raw_value,
                "grade": g.grade,
                "weight": weight,
                "included": g.grade is not None,
                "contribution": round(contribution, 4) if contribution is not None else None,
                "reason": g.reason,
                "source": g.source,
                "value_at": g.value_at,
            }
        )
    status = (
        "UNAVAILABLE" if score is None else "READY" if len(included) == len(FACTORS) else "PARTIAL"
    )
    return {
        "status": status,
        "score": round(score, 2) if score is not None else None,
        "hazard": round(hazard, 2) if hazard is not None else None,
        "exposure": round(exposure, 2) if exposure is not None else None,
        "combine": "sqrt_hx",
        "axes": axes,
        "included_weight_sum": round(wsum, 4),
        "factors": factors,
    }


def unavailable_reasons(grades: list[FactorGrade]) -> list[str]:
    names = {code: name for code, name, *_ in FACTORS}
    groups: dict[str, list[str]] = defaultdict(list)
    for g in grades:
        if g.reason:
            groups[g.reason].append(names[g.code])
    return [f"{reason}: {', '.join(ns)}" for reason, ns in groups.items()]


def compute_risk(session: Session, prediction: Prediction) -> dict[str, Any]:
    grades = grade_factors(session, prediction)
    return {
        "prediction_id": prediction.id,
        **aggregate(grades),
        "grade": None,
        "method_version": METHOD_VERSION,
        "unavailable_reasons": unavailable_reasons(grades),
    }
