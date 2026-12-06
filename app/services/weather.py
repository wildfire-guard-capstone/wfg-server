import logging
from datetime import datetime, timedelta
from typing import Any

from geoalchemy2.shape import to_shape
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Incident, WeatherHour
from app.db.models.enums import IncidentStatus
from app.repositories import incidents, predictions, weather
from app.repositories.engine_inputs import site_of
from app.weather import WeatherProvider, WeatherUnavailable, asos, get_weather
from app.weather.kma import KmaForecast, latest_observed_hour
from rules.core.direction import compass16

log = logging.getLogger(__name__)
REFRESH_DELAY = timedelta(hours=1, minutes=40)
STORED_ONLY = ("wind_max_1min", "fuel_moisture_1h")
SURFACE = "surface"


def prediction_weather_out(w: dict[str, Any]) -> dict[str, Any]:
    hours = [{k: v for k, v in h.items() if k not in STORED_ONLY} for h in w.get("hours") or []]
    return {**{k: v for k, v in w.items() if k != SURFACE}, "hours": hours}


def provider_from_settings() -> WeatherProvider:
    s = get_settings()
    options = {
        "file": {"path": s.weather_path},
        "kma": {"service_key": s.data_go_kr_api_key},
        "asos": {"auth_key": s.kma_api_key, "station": s.weather_station},
    }.get(s.weather, {})
    return get_weather(s.weather, **options)


def asos_provider_from_settings() -> WeatherProvider:
    s = get_settings()
    return get_weather("asos", auth_key=s.kma_api_key, station=s.weather_station)


def surface_from_settings(base_at: datetime) -> dict[str, Any] | None:
    s = get_settings()
    if not s.kma_api_key:
        return None
    try:
        return asos.surface(s.kma_api_key, base_at, s.weather_station)
    except WeatherUnavailable as e:
        log.warning("위험도용 지상관측을 받지 못함(%s): %s", base_at, e)
    except Exception as e:  # noqa: BLE001
        log.warning("위험도용 지상관측을 받지 못함(%s): %s", base_at, type(e).__name__)
    return None


def observer_from_settings() -> KmaForecast | None:
    s = get_settings()
    if s.weather != "kma":
        return None
    return get_weather("kma", service_key=s.data_go_kr_api_key)


def _now_out(
    *,
    observed_at: datetime,
    source: str,
    values: dict[str, Any],
    next_refresh_at: datetime | None,
    stale: bool,
) -> dict[str, Any]:
    wind_dir = values.get("wind_dir")
    return {
        "observed_at": observed_at,
        "source": source,
        "wind_dir": wind_dir,
        "wind_dir_name": None if wind_dir is None else compass16(wind_dir),
        "wind_speed": values.get("wind_speed"),
        "temp": values.get("temp"),
        "humidity": values.get("humidity"),
        "precip": values.get("precip"),
        "next_refresh_at": next_refresh_at,
        "stale": stale,
    }


def _row_out(row: WeatherHour, *, stale: bool) -> dict[str, Any]:
    keys = ("wind_dir", "wind_speed", "temp", "humidity", "precip")
    return _now_out(
        observed_at=row.at,
        source=row.source,
        values={k: getattr(row, k) for k in keys},
        next_refresh_at=None if stale else row.at + REFRESH_DELAY,
        stale=stale,
    )


def _from_prediction(session: Session, incident: Incident) -> dict[str, Any]:
    latest = incidents.latest_prediction(session, incident.id)
    if latest is None:
        raise WeatherUnavailable("예측 전이라 보여 줄 기상이 없습니다")
    w = predictions.get_prediction(session, latest[0]).weather
    first = (w.get("hours") or [{}])[0]
    return _now_out(
        observed_at=datetime.fromisoformat(first["at"]),
        source=w.get("source", ""),
        values=first,
        next_refresh_at=None,
        stale=False,
    )


def weather_now(
    session: Session, incident: Incident, *, observer: KmaForecast | None, now: datetime
) -> dict[str, Any]:
    if observer is None or incident.status is IncidentStatus.ENDED:
        return _from_prediction(session, incident)
    site = site_of(to_shape(incident.ignition_point))
    location = weather.grid_location(site)
    at = latest_observed_hour(now)
    row = weather.observation(session, location, at)
    if row is not None:
        return _row_out(row, stale=False)
    try:
        values = observer.observation(site, at)
    except WeatherUnavailable:
        log.warning("지금 날씨: 기상청 실패 — %s %s", location, at.isoformat(), exc_info=True)
        last = weather.latest_observation(session, location)
        if last is None:
            raise
        return _row_out(last, stale=True)
    weather.save_hours(
        session, [{"location": location, "source": "KMA_NCST", "issued_at": at, "at": at, **values}]
    )
    return _now_out(
        observed_at=at,
        source="KMA_NCST",
        values=values,
        next_refresh_at=at + REFRESH_DELAY,
        stale=False,
    )
