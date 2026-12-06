from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

from rules.core.facility import Points
from rules.core.reach import MAX_P, first_p

NEAR_M = 1000.0
CLOSE_M = 500.0
P5 = 5


@dataclass(frozen=True)
class Village:
    id: int
    name: str
    emd: str
    sigungu: str
    geom: BaseGeometry
    population: int
    pop65_est: int | None


@dataclass(frozen=True)
class AdminVillage:
    id: int
    village_id: int
    name: str
    seq: int
    hall_name: str | None = None
    hall: BaseGeometry | None = None
    geom: BaseGeometry | None = None


@dataclass(frozen=True)
class VillageField:
    evac_order: bool = False
    evacuated: bool = False
    pre_evac_done: bool = False
    alert_at: str | None = None
    reported_at: str | None = None


def near_p(target: BaseGeometry, ranges: Sequence[BaseGeometry]) -> tuple[int | None, bool]:
    p = first_p(target, ranges)
    if p is not None and p <= P5:
        return p, True
    if target.distance(ranges[P5]) <= CLOSE_M:
        return P5, False
    if p is not None:
        return p, True
    if target.distance(ranges[MAX_P]) <= NEAR_M:
        return MAX_P, False
    return None, False


@dataclass(frozen=True)
class AdminReached:
    admin: AdminVillage
    p: int | None
    houses: int
    touched: bool = True


@dataclass(frozen=True)
class Reached:
    village: Village
    p: int
    boundary_p: int
    houses: int
    houses_by_p: tuple[int, ...] = ()
    admin: tuple[AdminReached, ...] = ()
    touched: bool = True

    @property
    def by_houses(self) -> bool:
        return self.houses > 0

    @property
    def by_admin(self) -> bool:
        return bool(self.admin) and all(a.admin.geom is not None for a in self.admin)

    @property
    def zoned(self) -> bool:
        return len(self.admin) >= 2 and self.by_admin

    @property
    def reached_admin(self) -> list[AdminReached]:
        return [a for a in self.admin if a.p is not None] if self.zoned else []

    @property
    def share(self) -> float:
        total = sum(a.houses for a in self.admin)
        if not self.zoned or not total:
            return 1.0
        return sum(a.houses for a in self.reached_admin) / total

    @property
    def population(self) -> int:
        return round(self.village.population * self.share)

    @property
    def pop65_est(self) -> int | None:
        n = self.village.pop65_est
        return None if n is None else round(n * self.share)

    def unit_p(self, point: BaseGeometry) -> tuple[int | None, AdminReached | None]:
        if self.zoned:
            near = min(self.admin, key=lambda a: a.admin.geom.distance(point))
            return near.p, near
        return self.p, None

    def admin_at(self, point: BaseGeometry) -> AdminReached | None:
        zones = (a for a in self.admin if a.admin.geom is not None)
        return next((a for a in zones if a.admin.geom.intersects(point)), None)


@dataclass(frozen=True)
class EdgeOnly:
    village: Village
    boundary_p: int
    houses: int


def _xy(houses: Points) -> tuple[np.ndarray, np.ndarray]:
    xs, ys = houses
    return np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)


def _inside(area: BaseGeometry, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    if len(xs) == 0:
        return np.zeros(0, dtype=bool)
    return shapely.intersects_xy(area, xs, ys)


def houses_by_p(xs: np.ndarray, ys: np.ndarray, ranges: Sequence[BaseGeometry]) -> tuple[int, ...]:
    return tuple(int(_inside(r, xs, ys).sum()) for r in ranges[: MAX_P + 1])


def first_hit(counts: Sequence[int]) -> int | None:
    return next((p for p, n in enumerate(counts) if n), None)


def reached_villages(
    villages: Sequence[Village],
    ranges: Sequence[BaseGeometry],
    houses: Points = ((), ()),
    admin: Sequence[AdminVillage] = (),
) -> tuple[list[Reached], list[EdgeOnly]]:
    xs, ys = _xy(houses)
    by_village: dict[int, list[AdminVillage]] = {}
    for a in sorted(admin, key=lambda a: a.seq):
        by_village.setdefault(a.village_id, []).append(a)
    hits: list[Reached] = []
    edges: list[EdgeOnly] = []
    for v in villages:
        bp = first_p(v.geom, ranges)
        if bp is None:
            continue
        inside = _inside(v.geom, xs, ys)
        hx, hy = xs[inside], ys[inside]
        n = len(hx)
        counts = houses_by_p(hx, hy, ranges) if n else ()
        units = []
        for a in by_village.get(v.id, []):
            if a.geom is None:
                units.append(AdminReached(a, None, 0))
                continue
            zin = _inside(a.geom, hx, hy)
            p, touched = near_p(a.geom, ranges)
            units.append(AdminReached(a, p, int(zin.sum()), touched))
        hit = Reached(v, bp, bp, n, counts, tuple(units))
        if hit.by_admin:
            near = [u for u in units if u.p is not None]
            if not near:
                continue
            first = min(near, key=lambda u: (u.p, not u.touched))
            hit = replace(hit, p=first.p, touched=first.touched)
        hits.append(hit)
    hits.sort(key=lambda r: (r.p, not r.touched, r.village.name))
    edges.sort(key=lambda e: (e.boundary_p, e.village.name))
    return hits, edges
