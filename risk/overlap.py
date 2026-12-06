from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class Grid:
    x0: float
    y0: float
    cs: float
    h: int
    w: int

    def cell_box(self, r: np.ndarray, c: np.ndarray):
        x = self.x0 + c * self.cs
        y = self.y0 - r * self.cs
        return shapely.box(x, y - self.cs, x + self.cs, y)


@dataclass(frozen=True)
class Weights:
    rows: np.ndarray
    cols: np.ndarray
    frac: np.ndarray
    covered: float


def grid_weights(geom: BaseGeometry, grid: Grid) -> Weights:
    minx, miny, maxx, maxy = geom.bounds
    c0 = max(int(np.floor((minx - grid.x0) / grid.cs)), 0)
    c1 = min(int(np.ceil((maxx - grid.x0) / grid.cs)), grid.w)
    r0 = max(int(np.floor((grid.y0 - maxy) / grid.cs)), 0)
    r1 = min(int(np.ceil((grid.y0 - miny) / grid.cs)), grid.h)
    empty = Weights(np.array([], int), np.array([], int), np.array([]), 0.0)
    if c1 <= c0 or r1 <= r0 or geom.is_empty:
        return empty
    rr, cc = np.mgrid[r0:r1, c0:c1]
    rr, cc = rr.ravel(), cc.ravel()
    boxes = grid.cell_box(rr, cc)
    shapely.prepare(geom)
    inside = shapely.contains_properly(geom, boxes)
    area = np.where(inside, grid.cs * grid.cs, 0.0)
    edge = ~inside & shapely.intersects(geom, boxes)
    if edge.any():
        area[edge] = shapely.area(shapely.intersection(boxes[edge], geom))
    keep = area > 0
    total = area[keep].sum()
    if total <= 0:
        return empty
    return Weights(rr[keep], cc[keep], area[keep] / total, float(total / geom.area))


def weighted_mean(values: np.ndarray, w: Weights) -> float | None:
    if w.frac.size == 0:
        return None
    v = values[w.rows, w.cols].astype("float64")
    ok = ~np.isnan(v)
    if not ok.any():
        return None
    return float((v[ok] * w.frac[ok]).sum() / w.frac[ok].sum())


def zone_sum(zones: Iterable[tuple], geom: BaseGeometry) -> tuple[float, list]:
    total, hits = 0.0, []
    shapely.prepare(geom)
    for i, zone in enumerate(zones):
        z, n = zone[0], zone[1]
        pts = zone[2] if len(zone) > 2 else None
        if z.is_empty or z.area <= 0 or not geom.intersects(z):
            continue
        if pts is not None and len(pts):
            share = float(shapely.contains_xy(geom, pts[:, 0], pts[:, 1]).sum()) / len(pts)
            how = "houses"
        else:
            share = geom.intersection(z).area / z.area
            how = "area"
        if share <= 0:
            continue
        total += n * share
        hits.append((i, share, n * share, how))
    return total, hits
