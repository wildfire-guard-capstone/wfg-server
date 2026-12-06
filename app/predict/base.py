from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Protocol

from shapely.geometry.base import BaseGeometry

from app.weather.elmfire_input import ElmfireWeatherInput

HOURS = 8


@dataclass(frozen=True)
class PredictionRequest:
    start: BaseGeometry
    base_at: datetime
    site: tuple[float, float]
    weather: dict[str, Any] | None = None
    elmfire_weather: ElmfireWeatherInput | None = None


@dataclass(frozen=True)
class PredictionResult:
    slices: list[BaseGeometry]
    weather: dict[str, Any]
    source: str
    meta: dict[str, Any] = field(default_factory=dict)


class Predictor(Protocol):
    name: str

    def predict(self, request: PredictionRequest) -> PredictionResult: ...


def fixed_weather(
    base_at: datetime, wind_ms: float, wind_deg: float, source: str, **extra: float
) -> dict[str, Any]:
    start = base_at.replace(minute=0, second=0, microsecond=0)
    hours = [
        {
            "at": (start + timedelta(hours=h)).isoformat(),
            "wind_dir": wind_deg,
            "wind_speed": wind_ms,
            **extra,
        }
        for h in range(HOURS + 1)
    ]
    return {"source": source, "issued_at": None, "location": None, "hours": hours}
