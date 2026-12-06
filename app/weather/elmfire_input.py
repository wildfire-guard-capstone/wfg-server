import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from pyproj import Transformer

from app.weather.base import HOURS, KST, Weather, check_weather

NAMELIST_KEYS = {
    "ws": "WS_FILENAME",
    "wd": "WD_FILENAME",
    "m1": "M1_FILENAME",
    "m10": "M10_FILENAME",
    "m100": "M100_FILENAME",
}
GRID_KEYS = tuple(NAMELIST_KEYS)
SOURCES = ("stations", "deck")
_TO_5179 = Transformer.from_crs(4326, 5179, always_xy=True).transform


@dataclass(frozen=True)
class ElmfireWeatherRequest:
    base_at: datetime
    site: tuple[float, float]
    profile: Mapping[str, Any]
    weather: Weather | None = None


@dataclass(frozen=True)
class ElmfireWeatherInput:
    t0: datetime
    grids: dict[str, np.ndarray]
    weather: Weather
    meta: dict[str, Any] = field(default_factory=dict)
    lead: dict[str, np.ndarray] | None = None


class ElmfireWeatherSource(Protocol):
    name: str
    uses_server_weather: bool

    def build(self, request: ElmfireWeatherRequest) -> ElmfireWeatherInput: ...


def elmfire_bands(inp: "ElmfireWeatherInput") -> tuple[dict[str, np.ndarray], datetime]:
    if inp.lead is None:
        return inp.grids, inp.t0
    stacked = {k: np.concatenate([inp.lead[k][None], inp.grids[k]]) for k in GRID_KEYS}
    return stacked, inp.t0 - timedelta(hours=1)


def floor_hour(t: datetime) -> datetime:
    return t.astimezone(KST).replace(minute=0, second=0, microsecond=0)


def namelist_value(text: str, key: str) -> str:
    for line in text.splitlines():
        left, _, right = line.partition("=")
        if left.strip() == key:
            return right.split("!")[0].strip().strip("'\"")
    raise KeyError(key)


def deck_weather_profile(deck: Path) -> dict[str, Any]:
    import rasterio

    text = (Path(deck) / "elmfire.data").read_text(encoding="utf-8")
    name = namelist_value(text, NAMELIST_KEYS["ws"])
    with rasterio.open(Path(deck) / "inputs" / f"{name}.tif") as r:
        return r.profile.copy()


def site_cell(profile: Mapping[str, Any], site: tuple[float, float]) -> tuple[int, int]:
    lat, lon = site
    x, y = _TO_5179(lon, lat)
    t = profile["transform"]
    col, row = math.floor((x - t.c) / t.a), math.floor((y - t.f) / t.e)
    if not (0 <= row < profile["height"] and 0 <= col < profile["width"]):
        raise ValueError(f"발화점 {site}이 덱 기상 격자 밖입니다")
    return row, col


def cell_centre(profile: Mapping[str, Any], row: int, col: int) -> tuple[float, float]:
    t = profile["transform"]
    return t.c + (col + 0.5) * t.a, t.f + (row + 0.5) * t.e


def check_input(inp: ElmfireWeatherInput, profile: Mapping[str, Any]) -> ElmfireWeatherInput:
    shape = (HOURS + 1, profile["height"], profile["width"])
    for k in GRID_KEYS:
        a = inp.grids.get(k)
        if a is None or a.shape != shape:
            got = None if a is None else a.shape
            raise ValueError(f"ELMFIRE 기상 {k} 격자가 {shape}가 아닙니다: {got}")
        if not np.isfinite(a).all():
            raise ValueError(f"ELMFIRE 기상 {k} 격자에 빈 값이 있습니다")
        if inp.lead is not None:
            b = inp.lead.get(k)
            if b is None or b.shape != shape[1:] or not np.isfinite(b).all():
                got = None if b is None else b.shape
                raise ValueError(f"ELMFIRE 기상 {k} 앞 밴드가 {shape[1:]}가 아닙니다: {got}")
    g, _ = elmfire_bands(inp)
    moisture_ok = all(((g[k] >= 0) & (g[k] <= 100)).all() for k in ("m1", "m10", "m100"))
    if (g["ws"] < 0).any() or ((g["wd"] < 0) | (g["wd"] > 360)).any() or not moisture_ok:
        raise ValueError("ELMFIRE 기상 격자 값이 범위를 벗어납니다")
    check_weather(inp.weather)
    if datetime.fromisoformat(inp.weather["hours"][0]["at"]) != inp.t0:
        raise ValueError(f"발화점 9시간의 0시와 격자 0시({inp.t0})가 다릅니다")
    return inp


__all__ = [
    "GRID_KEYS",
    "NAMELIST_KEYS",
    "SOURCES",
    "ElmfireWeatherInput",
    "ElmfireWeatherRequest",
    "ElmfireWeatherSource",
    "cell_centre",
    "check_input",
    "deck_weather_profile",
    "elmfire_bands",
    "floor_hour",
    "namelist_value",
    "site_cell",
]
