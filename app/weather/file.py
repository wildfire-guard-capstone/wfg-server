import json
from dataclasses import dataclass
from pathlib import Path

from app.weather.base import Weather, WeatherRequest, check_weather


@dataclass(frozen=True)
class FileWeather:
    path: Path
    name: str = "file"

    def fetch(self, request: WeatherRequest) -> Weather:
        weather = json.loads(Path(self.path).read_text(encoding="utf-8"))
        for h in weather.get("hours") or []:
            h.setdefault("kind", "파일")
        return check_weather(weather)
