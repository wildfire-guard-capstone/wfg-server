import csv
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import Transformer

from app.weather.aws_minute import AwsMinute, hours_back
from app.weather.base import HOURS, KST, WeatherRequest, WeatherUnavailable
from app.weather.elmfire_input import (
    ElmfireWeatherInput,
    ElmfireWeatherRequest,
    cell_centre,
    floor_hour,
    site_cell,
)
from app.weather.kma import KmaForecast, grid
from spread.units import MPH_PER_MS
from spread.weather_field import (
    GUST_HOURS,
    Station,
    StationSeries,
    blend_at,
    interpolate,
    station_series,
)

STATIONS_CSV = Path(__file__).resolve().parents[2] / "config" / "weather_stations.csv"
_TO_5179 = Transformer.from_crs(4326, 5179, always_xy=True).transform
OBS_SHARE_MIN = 0.5


def load_stations(path: Path = STATIONS_CSV) -> list[tuple[Station, tuple[float, float]]]:
    out = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            lat, lon = float(r["lat"]), float(r["lon"])
            x, y = _TO_5179(lon, lat)
            out.append((Station(r["stn"], x, y, r["name"]), (lat, lon)))
    return out


def bounds_of(profile: Mapping) -> tuple[float, float, float, float]:
    t = profile["transform"]
    x0, y1 = t.c, t.f
    return x0, y1 + t.e * profile["height"], x0 + t.a * profile["width"], y1


def _outcome(f: Future) -> tuple[Any, Exception | None]:
    try:
        return f.result(), None
    except (WeatherUnavailable, ValueError, KeyError) as e:
        return None, e


@dataclass
class StationField:
    observed: Callable[[str, datetime, datetime], Mapping[datetime, Mapping]]
    forecast: Callable[[tuple[float, float], datetime], Mapping[datetime, Mapping]]
    stations: list[tuple[Station, tuple[float, float]]] = field(default_factory=load_stations)
    buffer_m: float = 20_000.0
    min_stations: int = 3
    workers: int = 25
    name: str = "stations"
    uses_server_weather: bool = False

    def select(self, profile: Mapping) -> list[tuple[Station, tuple[float, float]]]:
        x0, y0, x1, y1 = bounds_of(profile)
        b = self.buffer_m
        return [
            s for s in self.stations if x0 - b <= s[0].x <= x1 + b and y0 - b <= s[0].y <= y1 + b
        ]

    def build(self, request: ElmfireWeatherRequest) -> ElmfireWeatherInput:
        base_at, profile = request.base_at, request.profile
        t0 = floor_hour(base_at)
        chosen = self.select(profile)
        cell_of = {st.id: grid(*site) for st, site in chosen}
        sites = {cell_of[st.id]: site for st, site in reversed(chosen)}
        start = hours_back(base_at, GUST_HOURS - 1)
        began = time.monotonic()
        with ThreadPoolExecutor(max_workers=max(1, self.workers)) as ex:
            obs_jobs = {st.id: ex.submit(self.observed, st.id, start, base_at) for st, _ in chosen}
            fc_jobs = {key: ex.submit(self.forecast, site, base_at) for key, site in sites.items()}
            obs = {k: _outcome(f) for k, f in obs_jobs.items()}
            fcs = {k: _outcome(f) for k, f in fc_jobs.items()}
        fetch_s = round(time.monotonic() - began, 1)

        used, series, skipped = [], [], {}
        for st, _ in chosen:
            (o, o_err), (fc, fc_err) = obs[st.id], fcs[cell_of[st.id]]
            try:
                if o_err or fc_err:
                    raise o_err or fc_err
                s = station_series(o, fc, t0)
            except (WeatherUnavailable, ValueError, KeyError) as e:
                skipped[st.id] = str(e)[:120]
                continue
            used.append(st)
            series.append(s)
        if len(used) < self.min_stations:
            raise WeatherUnavailable(
                f"기상 격자에 쓸 관측소가 {len(used)}곳뿐입니다"
                f"(최소 {self.min_stations}): {skipped}"
            )

        grids = interpolate(used, series, profile)
        lead, lead_obs = lead_band(used, series, {st.id: obs[st.id][0] for st in used}, t0, profile)
        row, col = site_cell(profile, request.site)
        mix = blend_at(used, series, *cell_centre(profile, row, col))
        hours = []
        for h in range(HOURS + 1):
            values = {k: mix[k][h] for k in ("mean", "ta", "hm")}
            if missing := [k for k, v in values.items() if v is None]:
                raise WeatherUnavailable(f"발화점 칸 +{h}시간 {missing} 값이 없습니다")
            observed = h == 0 and mix["obs_share0"] >= OBS_SHARE_MIN
            hours.append(
                {
                    "at": (t0 + timedelta(hours=h)).isoformat(),
                    "kind": "관측" if observed else "예보",
                    "wind_dir": round(float(grids["wd"][h, row, col]), 1),
                    "wind_speed": round(values["mean"], 2),
                    "wind_max_1min": round(float(grids["ws"][h, row, col]) / MPH_PER_MS, 2),
                    "fuel_moisture_1h": round(float(grids["m1"][h, row, col]), 2),
                    "temp": round(values["ta"], 1),
                    "humidity": round(values["hm"], 1),
                    "precip": round(mix["rn"][h] or 0.0, 1),
                }
            )
        issued_all = (h.get("issued_at") for fc, _ in fcs.values() if fc for h in fc.values())
        issued = next((v for v in issued_all if v), None)
        lat, lon = request.site
        weather = {
            "source": "KMA_STATIONS",
            "issued_at": issued,
            "location": {"lat": lat, "lon": lon},
            "hours": hours,
        }
        kinds = [k for s in series for k in s.kind]
        meta = {
            "source": self.name,
            "stations": [s.id for s in used],
            "skipped": skipped,
            "kinds": {k: kinds.count(k) for k in sorted(set(kinds))},
            "gust_factor": {
                s.id: round(x.gust_factor, 3) for s, x in zip(used, series, strict=True)
            },
            "forecast_grids": len(sites),
            "hour0_observed_share": round(mix["obs_share0"], 3),
            "lead_observed": lead_obs,
            "site_cell": [row, col],
            "fetch_s": fetch_s,
        }
        return ElmfireWeatherInput(t0, grids, weather, meta, lead)


def lead_band(
    stations: list[Station],
    series: list[StationSeries],
    observed: Mapping[str, Mapping[datetime, Mapping] | None],
    t0: datetime,
    profile: Mapping,
) -> tuple[dict[str, np.ndarray], int]:
    prev, n_obs, one = t0 - timedelta(hours=1), 0, []
    for st, s in zip(stations, series, strict=True):
        o = (observed.get(st.id) or {}).get(prev) or {}
        if o.get("gust") is not None and o.get("wd") is not None:
            ws, wd, n_obs = o["gust"], o["wd"], n_obs + 1
        else:
            ws, wd = s.ws[0], s.wd[0]
        one.append(StationSeries(ws=[ws], wd=[wd], m1=[s.m1[0]], m10=[s.m10[0]], m100=[s.m100[0]]))
    grids = interpolate(stations, one, profile)
    return {k: a[0] for k, a in grids.items()}, n_obs


def kma_forecast(service_key: str) -> Callable[[tuple[float, float], datetime], dict]:
    provider = KmaForecast(service_key)

    def fetch(site: tuple[float, float], base_at: datetime) -> dict[datetime, dict[str, Any]]:
        w = provider.fetch(WeatherRequest(site, base_at))
        out = {}
        for h in w["hours"]:
            t = datetime.fromisoformat(h["at"]).astimezone(KST)
            out[t] = {
                "ws": h["wind_speed"],
                "wd": h["wind_dir"],
                "ta": h["temp"],
                "hm": h["humidity"],
                "rn": h["precip"],
                "issued_at": w.get("issued_at"),
            }
        return out

    return fetch


def station_field(kma_api_key: str, data_go_kr_api_key: str, **options: Any) -> StationField:
    aws = AwsMinute(kma_api_key)
    return StationField(aws.fetch, kma_forecast(data_go_kr_api_key), **options)


__all__ = ["StationField", "bounds_of", "kma_forecast", "load_stations", "station_field"]
