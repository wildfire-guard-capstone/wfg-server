from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from shapely.geometry.base import BaseGeometry

RANGE_COUNT = 9


def range_areas(ranges: Sequence[BaseGeometry]) -> list[float]:
    if len(ranges) != RANGE_COUNT:
        raise ValueError(f"범위는 P0 ~ P8 {RANGE_COUNT}개여야 한다: {len(ranges)}개")
    return [geom.area / 10_000 for geom in ranges]


@dataclass(frozen=True)
class Crossing:
    threshold_ha: float
    p: int
    area_ha: float


def first_over(
    now_ha: float, slices: Sequence[tuple[int, float]], thresholds_ha: Iterable[float]
) -> list[Crossing]:
    ordered = sorted(slices)
    crossings = []
    for threshold in sorted(set(thresholds_ha)):
        if now_ha >= threshold:
            continue
        hit = next(((p, ha) for p, ha in ordered if ha >= threshold), None)
        if hit is not None:
            crossings.append(Crossing(threshold, *hit))
    return crossings
