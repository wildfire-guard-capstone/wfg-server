from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from app.weather.base import HOURS, KST, WeatherUnavailable
from app.weather.elmfire_input import (
    NAMELIST_KEYS,
    ElmfireWeatherInput,
    ElmfireWeatherRequest,
    floor_hour,
    namelist_value,
    site_cell,
)

MS_PER_MPH = 0.44704


def deck_start(namelist: str) -> datetime:
    year = int(float(namelist_value(namelist, "CURRENT_YEAR")))
    hour = int(float(namelist_value(namelist, "HOUR_OF_YEAR")))
    return datetime(year, 1, 1, tzinfo=KST) + timedelta(hours=hour)


@dataclass(frozen=True)
class DeckWeather:
    deck: Path
    mean_raster: str = "ws"
    name: str = "deck"
    uses_server_weather: bool = True

    def _read(self, raster: str, bands: list[int], profile: dict[str, Any]) -> np.ndarray:
        import rasterio

        with rasterio.open(Path(self.deck) / "inputs" / f"{raster}.tif") as r:
            if (r.width, r.height) != (profile["width"], profile["height"]):
                raise ValueError(f"덱 {raster} 격자가 기상 격자와 크기가 다릅니다")
            return r.read(bands).astype("float32")

    def build(self, request: ElmfireWeatherRequest) -> ElmfireWeatherInput:
        import rasterio

        namelist = (Path(self.deck) / "elmfire.data").read_text(encoding="utf-8")
        files = {k: namelist_value(namelist, key) for k, key in NAMELIST_KEYS.items()}
        start, t0 = deck_start(namelist), floor_hour(request.base_at)
        with rasterio.open(Path(self.deck) / "inputs" / f"{files['ws']}.tif") as r:
            n = r.count
        offset = (t0 - start).total_seconds() / 3600
        if offset != int(offset) or not 0 <= offset <= n - (HOURS + 1):
            last = start + timedelta(hours=n - 1)
            raise WeatherUnavailable(
                f"시연 기상(덱)은 {start:%Y-%m-%d %H:%M} ~ {last:%m-%d %H:%M}만 있습니다"
                f"(요청 0시 {t0:%Y-%m-%d %H:%M})"
            )
        bands = list(range(int(offset) + 1, int(offset) + HOURS + 2))
        grids = {k: self._read(f, bands, request.profile) for k, f in files.items()}
        lead_band = bands[0] - 1 if bands[0] > 1 else None
        lead = (
            {k: self._read(f, [lead_band], request.profile)[0] for k, f in files.items()}
            if lead_band
            else None
        )

        server = request.weather
        if not server or len(server.get("hours") or []) != HOURS + 1:
            raise WeatherUnavailable(
                "시연 기상에는 서버 기상(기온 · 습도 · 강수 9시간)이 필요합니다"
            )
        for h, sh in enumerate(server["hours"]):
            if datetime.fromisoformat(sh["at"]) != t0 + timedelta(hours=h):
                raise WeatherUnavailable(
                    f"서버 기상 +{h}시간 시각이 덱과 맞지 않습니다: {sh['at']}"
                )
        row, col = site_cell(request.profile, request.site)
        mean = self._read(self.mean_raster, bands, request.profile)[:, row, col] * MS_PER_MPH
        hours = [
            {
                "at": (t0 + timedelta(hours=h)).isoformat(),
                "kind": "관측",
                "wind_dir": round(float(grids["wd"][h, row, col]), 1),
                "wind_speed": round(float(mean[h]), 2),
                "wind_max_1min": round(float(grids["ws"][h, row, col]) * MS_PER_MPH, 2),
                "fuel_moisture_1h": round(float(grids["m1"][h, row, col]), 2),
                "temp": float(sh["temp"]),
                "humidity": float(sh["humidity"]),
                "precip": float(sh["precip"]),
            }
            for h, sh in enumerate(server["hours"])
        ]
        lat, lon = request.site
        weather = {
            "source": "AWS_OBS",
            "issued_at": None,
            "location": {"lat": lat, "lon": lon},
            "hours": hours,
        }
        meta = {
            "source": self.name,
            "deck": str(self.deck),
            "deck_start": start.isoformat(),
            "bands": [bands[0], bands[-1]],
            "lead_band": lead_band,
            "temp_humidity_from": server.get("source"),
            "site_cell": [row, col],
        }
        return ElmfireWeatherInput(t0, grids, weather, meta, lead)


__all__ = ["DeckWeather", "deck_start"]
