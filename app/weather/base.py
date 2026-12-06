from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
HOURS = 8
HOUR_KEYS = ("at", "kind", "wind_dir", "wind_speed", "temp", "humidity", "precip")

Weather = dict[str, Any]


@dataclass(frozen=True)
class WeatherRequest:
    site: tuple[float, float]
    base_at: datetime


class WeatherUnavailable(Exception):
    pass


class WeatherProvider(Protocol):
    name: str

    def fetch(self, request: WeatherRequest) -> Weather: ...


def hour_slots(base_at: datetime) -> list[datetime]:
    start = base_at.astimezone(KST).replace(minute=0, second=0, microsecond=0)
    return [start + timedelta(hours=h) for h in range(HOURS + 1)]


def hour(
    at: datetime,
    kind: str,
    wind_dir: float,
    wind_speed: float,
    temp: float,
    humidity: float,
    precip: float,
) -> dict[str, Any]:
    return {
        "at": at.isoformat(),
        "kind": kind,
        "wind_dir": float(wind_dir),
        "wind_speed": float(wind_speed),
        "temp": float(temp),
        "humidity": float(humidity),
        "precip": float(precip),
    }


def check_weather(weather: Weather) -> Weather:
    hours = weather.get("hours") or []
    if len(hours) != HOURS + 1:
        raise ValueError(f"기상이 {len(hours)}시간입니다({HOURS + 1}개 필요)")
    for i, h in enumerate(hours):
        missing = [k for k in HOUR_KEYS if h.get(k) is None]
        if missing:
            raise ValueError(f"기상 +{i}시간에 {missing} 값이 없습니다")
        if not 0 <= h["wind_dir"] <= 360 or h["wind_speed"] < 0 or h["precip"] < 0:
            raise ValueError(f"기상 +{i}시간 값이 범위를 벗어납니다")
        if not 0 <= h["humidity"] <= 100:
            raise ValueError(f"기상 +{i}시간 습도가 0 ~ 100이 아닙니다")
    return weather
