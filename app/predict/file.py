import json
from dataclasses import dataclass
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

from app.predict.base import HOURS, PredictionRequest, PredictionResult, fixed_weather


@dataclass(frozen=True)
class FilePredictor:
    path: Path
    crs: int = 4326
    weather_path: Path | None = None
    wind_ms: float = 4.0
    wind_deg: float = 270.0
    name: str = "file"

    def predict(self, request: PredictionRequest) -> PredictionResult:
        data = json.loads(Path(self.path).read_text(encoding="utf-8"))
        by_hour = {}
        for f in data["features"]:
            hour = int(f["properties"]["hour"])
            by_hour[hour] = shape(f["geometry"])
        missing = [h for h in range(1, HOURS + 1) if h not in by_hour]
        if missing:
            raise ValueError(f"{self.path}: P{missing} 범위가 없습니다(hour 1 ~ {HOURS} 필요)")
        slices = [by_hour[h] for h in range(1, HOURS + 1)]
        if self.crs != 5179:
            to_5179 = Transformer.from_crs(self.crs, 5179, always_xy=True).transform
            slices = [transform(to_5179, g) for g in slices]
        if self.weather_path:
            weather = json.loads(Path(self.weather_path).read_text(encoding="utf-8"))
        else:
            weather = request.weather or fixed_weather(
                request.base_at, self.wind_ms, self.wind_deg, "FILE_FIXED"
            )
        meta = {"path": str(self.path), "crs": self.crs}
        return PredictionResult(slices, weather, self.name, meta)
