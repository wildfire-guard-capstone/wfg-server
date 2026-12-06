from dataclasses import dataclass
from datetime import datetime
from math import exp
from typing import Any

import numpy as np

from spread.units import MPH_PER_MS

LAGS_H = {"m1": 1.0, "m10": 10.0, "m100": 100.0}
RAIN_MM = 0.5
EMC_MIN, EMC_MAX = 1.0, 35.0
M_MIN, M_MAX = 2.0, 35.0


def emc_percent(temp_c: float, rh: float) -> float:
    tf = temp_c * 9 / 5 + 32
    if rh < 10:
        e = 0.03229 + 0.281073 * rh - 0.000578 * rh * tf
    elif rh < 50:
        e = 2.22749 + 0.160107 * rh - 0.01478 * tf
    else:
        e = 21.0606 + 0.005565 * rh**2 - 0.00035 * rh * tf - 0.483199 * rh
    return min(max(e, EMC_MIN), EMC_MAX)


def dead_fuel_moisture(
    hours: list[dict[str, Any]], init: dict[str, float] | None = None
) -> dict[str, list[float]]:
    emc = [
        EMC_MAX if h["precip"] >= RAIN_MM else emc_percent(h["temp"], h["humidity"]) for h in hours
    ]
    out: dict[str, list[float]] = {}
    for name, tau in LAGS_H.items():
        keep = exp(-1.0 / tau)
        m = [(init or {}).get(name, emc[0])]
        for e in emc[1:]:
            m.append(e + (m[-1] - e) * keep)
        out[name] = [round(min(max(v, M_MIN), M_MAX), 3) for v in m]
    return out


@dataclass(frozen=True)
class ElmfireWeather:
    t0: datetime
    ws_mph: list[float]
    wd_deg: list[float]
    m1: list[float]
    m10: list[float]
    m100: list[float]

    @property
    def bands(self) -> dict[str, list[float]]:
        return {
            "ws": self.ws_mph,
            "wd": self.wd_deg,
            "m1": self.m1,
            "m10": self.m10,
            "m100": self.m100,
        }

    def grids(self, shape: tuple[int, int]) -> dict[str, np.ndarray]:
        return {
            k: np.broadcast_to(np.asarray(v, "float32")[:, None, None], (len(v), *shape)).copy()
            for k, v in self.bands.items()
        }


def to_elmfire(
    weather: dict[str, Any], wind_mult: float = 1.0, init: dict[str, float] | None = None
) -> ElmfireWeather:
    hours = weather["hours"]
    if not hours:
        raise ValueError("기상 hours가 비었습니다")
    t0 = datetime.fromisoformat(hours[0]["at"])
    for i, h in enumerate(hours):
        if (datetime.fromisoformat(h["at"]) - t0).total_seconds() != i * 3600:
            raise ValueError(f"기상 +{i}시간의 시각이 1시간 간격이 아닙니다: {h['at']}")
    moisture = dead_fuel_moisture(hours, init)
    return ElmfireWeather(
        t0=t0,
        ws_mph=[round(h["wind_speed"] * wind_mult * MPH_PER_MS, 3) for h in hours],
        wd_deg=[float(h["wind_dir"]) % 360 for h in hours],
        **moisture,
    )


def hour_of_year(t: datetime) -> int:
    return (t.timetuple().tm_yday - 1) * 24 + t.hour
