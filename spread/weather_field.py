from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from math import exp

import numpy as np

from spread.units import MPH_PER_MS
from spread.weather_input import EMC_MAX, LAGS_H, M_MAX, M_MIN, RAIN_MM, emc_percent

HOURS = 8
IDW_POWER = 2.0
IDW_MIN_M = 500.0
GUST_LO, GUST_HI = 1.0, 3.0
GUST_HOURS = 3
MIN_MEAN_MS = 0.5

Hourly = Mapping[datetime, Mapping[str, float | None]]


@dataclass(frozen=True)
class Station:
    id: str
    x: float
    y: float
    name: str = ""


def gust_factor(obs: Hourly, until: datetime, hours: int = GUST_HOURS) -> float:
    g = m = 0.0
    for t in [until - timedelta(hours=h) for h in range(hours)]:
        o = obs.get(t) or {}
        if o.get("gust") is not None and o.get("mean") is not None and o["mean"] >= MIN_MEAN_MS:
            g, m = g + o["gust"], m + o["mean"]
    if m == 0:
        return 1.0
    return float(min(max(g / m, GUST_LO), GUST_HI))


@dataclass
class StationSeries:
    ws: list[float] = field(default_factory=list)
    wd: list[float] = field(default_factory=list)
    m1: list[float] = field(default_factory=list)
    m10: list[float] = field(default_factory=list)
    m100: list[float] = field(default_factory=list)
    kind: list[str] = field(default_factory=list)
    gust_factor: float = 1.0
    mean: list[float | None] = field(default_factory=list)
    ta: list[float | None] = field(default_factory=list)
    hm: list[float | None] = field(default_factory=list)
    rn: list[float | None] = field(default_factory=list)


def _emc(h: Mapping[str, float | None]) -> float | None:
    if h.get("ta") is None or h.get("hm") is None:
        return None
    if (h.get("rn") or 0.0) >= RAIN_MM:
        return EMC_MAX
    return emc_percent(h["ta"], h["hm"])


def station_series(
    obs: Hourly,
    fc: Hourly,
    t0: datetime,
    moisture0: Mapping[str, float] | None = None,
    hours: int = HOURS,
) -> StationSeries:
    s = StationSeries(gust_factor=gust_factor(obs, t0))
    keys = ("ws", "mean", "wd", "ta", "hm", "rn")
    prev: dict[str, float | None] = {k: None for k in keys} | {"rn": 0.0}
    rows = []
    for h in range(hours + 1):
        t = t0 + timedelta(hours=h)
        o, f = obs.get(t) or {}, fc.get(t) or {}
        if h == 0 and o.get("gust") is not None and o.get("wd") is not None:
            row = {"ws": o["gust"], "mean": o.get("mean"), "wd": o["wd"], "ta": o.get("ta"),
                   "hm": o.get("hm"), "rn": o.get("rn"), "kind": "관측"}  # fmt: skip
        elif f.get("ws") is not None and f.get("wd") is not None:
            row = {"ws": f["ws"] * s.gust_factor, "mean": f["ws"], "wd": f["wd"],
                   "ta": f.get("ta"), "hm": f.get("hm"), "rn": f.get("rn"),
                   "kind": "예보"}  # fmt: skip
        else:
            row = {**prev, "kind": "지속"}
        for k in ("ta", "hm"):
            if row[k] is None:
                row[k] = prev[k]
        prev = {k: row[k] for k in keys}
        rows.append(row)
    if rows[0]["ws"] is None:
        raise ValueError("0시 풍속이 관측에도 예보에도 없습니다")

    s.ws = [round(float(r["ws"]), 3) for r in rows]
    s.wd = [float(r["wd"]) % 360 for r in rows]
    s.kind = [r["kind"] for r in rows]
    for k in ("mean", "ta", "hm", "rn"):
        setattr(s, k, [None if r[k] is None else float(r[k]) for r in rows])

    emcs = [_emc(r) for r in rows]
    known = [e for e in emcs if e is not None]
    if not known:
        if moisture0 is None or len(moisture0) < len(LAGS_H):
            raise ValueError("기온 · 습도도 0시 연료수분도 없습니다")
        for name in LAGS_H:
            setattr(s, name, [round(float(moisture0[name]), 3)] * (hours + 1))
        return s
    emcs = [e if e is not None else known[0] for e in emcs]
    m0 = dict(moisture0 or {})
    if len(m0) < len(LAGS_H):
        m0 = {**_spin_up(obs, t0, emcs[0]), **m0}
    for name, tau in LAGS_H.items():
        keep, m = exp(-1.0 / tau), [m0[name]]
        for e in emcs[1:]:
            m.append(e + (m[-1] - e) * keep)
        setattr(s, name, [round(min(max(v, M_MIN), M_MAX), 3) for v in m])
    return s


def _spin_up(obs: Hourly, t0: datetime, emc0: float) -> dict[str, float]:
    past = sorted(t for t in obs if t <= t0)
    emcs = [e for e in (_emc(obs[t]) for t in past) if e is not None]
    if not emcs:
        return {name: emc0 for name in LAGS_H}
    out = {}
    for name, tau in LAGS_H.items():
        keep, m = exp(-1.0 / tau), emcs[0]
        for e in emcs[1:]:
            m = e + (m - e) * keep
        out[name] = m
    return out


def grid_centres(profile: Mapping) -> tuple[np.ndarray, np.ndarray]:
    t = profile["transform"]
    cols = np.arange(profile["width"]) + 0.5
    rows = np.arange(profile["height"]) + 0.5
    return t.c + cols * t.a, t.f + rows * t.e


def idw_weights(
    stations: Sequence[Station], profile: Mapping, power: float = IDW_POWER,
    min_m: float = IDW_MIN_M,
) -> np.ndarray:  # fmt: skip
    xs, ys = grid_centres(profile)
    gx, gy = np.meshgrid(xs, ys)
    px = np.array([s.x for s in stations])
    py = np.array([s.y for s in stations])
    d = np.hypot(gx[..., None] - px, gy[..., None] - py)
    w = 1.0 / np.maximum(d, min_m) ** power
    return w / w.sum(-1, keepdims=True)


def point_weights(
    stations: Sequence[Station], x: float, y: float, power: float = IDW_POWER,
    min_m: float = IDW_MIN_M,
) -> np.ndarray:  # fmt: skip
    d = np.hypot(np.array([s.x for s in stations]) - x, np.array([s.y for s in stations]) - y)
    w = 1.0 / np.maximum(d, min_m) ** power
    return w / w.sum()


def blend_at(
    stations: Sequence[Station], series: Sequence[StationSeries], x: float, y: float
) -> dict[str, list[float | None] | float]:
    w = point_weights(stations, x, y)
    out: dict[str, list[float | None] | float] = {}
    for k in ("mean", "ta", "hm", "rn"):
        hours = []
        for h in range(len(series[0].kind)):
            pairs = [(wi, getattr(s, k)[h]) for wi, s in zip(w, series, strict=True)]
            pairs = [(wi, v) for wi, v in pairs if v is not None]
            total = sum(wi for wi, _ in pairs)
            hours.append(sum(wi * v for wi, v in pairs) / total if pairs else None)
        out[k] = hours
    out["obs_share0"] = float(
        sum(wi for wi, s in zip(w, series, strict=True) if s.kind[0] == "관측")
    )
    return out


def interpolate(
    stations: Sequence[Station], series: Sequence[StationSeries], profile: Mapping
) -> dict[str, np.ndarray]:
    if not stations:
        raise ValueError("관측소가 없습니다")
    w = idw_weights(stations, profile)

    def blend(k: str) -> np.ndarray:
        v = np.array([getattr(s, k) for s in series], "float64").T
        return np.einsum("rcs,hs->hrc", w, v)

    ws = np.array([s.ws for s in series], "float64").T
    wd = np.radians(np.array([s.wd for s in series], "float64").T)
    u = np.einsum("rcs,hs->hrc", w, -ws * np.sin(wd))
    v = np.einsum("rcs,hs->hrc", w, -ws * np.cos(wd))
    out = {
        "ws": blend("ws") * MPH_PER_MS,
        "wd": (np.degrees(np.arctan2(-u, -v)) + 360) % 360,
        "m1": blend("m1"),
        "m10": blend("m10"),
        "m100": blend("m100"),
    }
    return {k: a.astype("float32") for k, a in out.items()}
