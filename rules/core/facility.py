from collections.abc import Sequence
from dataclasses import dataclass

import shapely
from shapely.geometry.base import BaseGeometry

Points = tuple[Sequence[float], Sequence[float]]


def count_in(area: BaseGeometry, points: Points) -> int:
    xs, ys = points
    if len(xs) == 0:
        return 0
    return int(shapely.intersects_xy(area, xs, ys).sum())


@dataclass(frozen=True)
class FacilityCount:
    houses: int
    heritage: int
    is_minimum: bool = True

    @property
    def total(self) -> int:
        return self.houses + self.heritage


def count_facilities(
    p5: BaseGeometry, houses: Points, heritage: Sequence[BaseGeometry]
) -> FacilityCount:
    return FacilityCount(
        houses=count_in(p5, houses), heritage=sum(1 for g in heritage if g.intersects(p5))
    )
