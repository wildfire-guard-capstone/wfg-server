from collections.abc import Sequence

from shapely.geometry.base import BaseGeometry

MAX_P = 8


def touches(target: BaseGeometry, area: BaseGeometry) -> bool:
    if not target.intersects(area):
        return False
    if area.area == 0:
        return True
    if target.area > 0:
        return target.intersection(area).area > 0
    if target.length > 0:
        return target.intersection(area).length > 0
    return True


def first_p(target: BaseGeometry, ranges: Sequence[BaseGeometry], start: int = 0) -> int | None:
    if not touches(target, ranges[MAX_P]):
        return None
    lo, hi = start, MAX_P
    while lo < hi:
        mid = (lo + hi) // 2
        if touches(target, ranges[mid]):
            hi = mid
        else:
            lo = mid + 1
    return lo
