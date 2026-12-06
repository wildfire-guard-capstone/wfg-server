from pathlib import Path
from typing import Any

from app.weather.asos import AsosObserved
from app.weather.base import Weather, WeatherProvider, WeatherRequest, WeatherUnavailable
from app.weather.file import FileWeather
from app.weather.kma import KmaForecast

WEATHERS = {
    "file": FileWeather,
    "kma": KmaForecast,
    "asos": AsosObserved,
}
REQUIRED = {"file": "path", "kma": "service_key", "asos": "auth_key"}


def get_weather(name: str, **options: Any) -> WeatherProvider:
    if name not in WEATHERS:
        raise ValueError(f"모르는 기상: {name} (가능: {', '.join(WEATHERS)})")
    need = REQUIRED.get(name)
    if need and not options.get(need):
        raise ValueError(f"기상 {name}에는 {need} 설정이 필요합니다")
    if name == "file":
        options["path"] = Path(options["path"])
    return WEATHERS[name](**options)


__all__ = [
    "WEATHERS",
    "Weather",
    "WeatherProvider",
    "WeatherRequest",
    "WeatherUnavailable",
    "get_weather",
]
