import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from shapely.geometry.base import BaseGeometry

from risk.criteria import grade
from risk.overlap import Grid, Weights, grid_weights, weighted_mean

HOURS = (0, 1, 2, 3, 4, 5)
RAIN_HOURS = (1, 2, 3, 4, 5)
MODES = ("mean_0_5", "at_p5")


@dataclass(frozen=True)
class GridField:
    values: np.ndarray
    grid: Grid


Field = float | GridField | None


@dataclass(frozen=True)
class Summary:
    grade: float | None
    value: float | None
    hours: tuple[int, ...]
    detail: list


class _WeightCache:
    def __init__(self, geom: BaseGeometry):
        self.geom = geom
        self._by_grid: dict[Grid, Weights] = {}

    def get(self, grid: Grid) -> Weights:
        if grid not in self._by_grid:
            self._by_grid[grid] = grid_weights(self.geom, grid)
        return self._by_grid[grid]


def _field_grade(key: str, f: Field, wc: _WeightCache) -> tuple[float | None, float | None]:
    if f is None:
        return None, None
    if isinstance(f, GridField):
        w = wc.get(f.grid)
        return weighted_mean(grade(key, f.values), w), weighted_mean(f.values, w)
    if isinstance(f, float | int) and not math.isnan(f):
        return float(grade(key, [f])[0]), float(f)
    return None, None


def _sum_fields(fields: Sequence[Field]) -> Field:
    if any(f is None for f in fields):
        return None
    if all(isinstance(f, GridField) for f in fields):
        g = fields[0].grid
        if any(f.grid != g for f in fields):
            raise ValueError("강수 격자가 시각마다 다르다")
        return GridField(np.sum([f.values for f in fields], axis=0), g)
    if any(isinstance(f, GridField) for f in fields):
        raise ValueError("강수가 시각마다 점 · 격자로 섞였다")
    return float(sum(fields))


def summarize(
    key: str, by_hour: dict[int, Field], geom: BaseGeometry, mode: str = "mean_0_5", wc=None
) -> Summary:
    if mode not in MODES:
        raise ValueError(f"mode는 {MODES} 중 하나")
    wc = wc or _WeightCache(geom)
    if key == "precip":
        hours = RAIN_HOURS if mode == "mean_0_5" else (5,)
        total = _sum_fields([by_hour.get(h) for h in hours])
        g, v = _field_grade(key, total, wc)
        return Summary(g, v, hours, [(hours, v, g)])
    hours = HOURS if mode == "mean_0_5" else (5,)
    detail = []
    for h in hours:
        g, v = _field_grade(key, by_hour.get(h), wc)
        detail.append((h, v, g))
    if any(g is None for _, _, g in detail):
        return Summary(None, None, hours, detail)
    gs = [g for _, _, g in detail]
    vs = [v for _, v, _ in detail]
    return Summary(sum(gs) / len(gs), sum(vs) / len(vs), hours, detail)


def summarize_once(key: str, f: Field, geom: BaseGeometry, wc=None) -> Summary:
    g, v = _field_grade(key, f, wc or _WeightCache(geom))
    return Summary(g, v, (0,), [(0, v, g)])


def emc_simard(temp_c: float, rh_pct: float) -> float:
    tf = temp_c * 9 / 5 + 32
    h = rh_pct
    if h < 10:
        return 0.03229 + 0.281073 * h - 0.000578 * h * tf
    if h < 50:
        return 2.22749 + 0.160107 * h - 0.01478 * tf
    return 21.0606 + 0.005565 * h * h - 0.00035 * h * tf - 0.483199 * h


def dead_fuel_moisture(
    temps: Sequence[float], rhs: Sequence[float], rains: Sequence[float], tau_h: float = 1.0
) -> list[float]:
    e = [min(max(emc_simard(t, h), 1.0), 35.0) for t, h in zip(temps, rhs, strict=True)]
    e = [35.0 if r >= 0.5 else x for x, r in zip(e, rains, strict=True)]
    k = math.exp(-1.0 / tau_h)
    out, m = [], e[0]
    for x in e:
        m = x + (m - x) * k
        out.append(min(max(m, 2.0), 35.0))
    return out
