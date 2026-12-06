from math import atan2, degrees

from shapely.geometry.base import BaseGeometry

COMPASS16 = (
    "북", "북북동", "북동", "동북동", "동", "동남동", "남동", "남남동",
    "남", "남남서", "남서", "서남서", "서", "서북서", "북서", "북북서",
)  # fmt: skip
COMPASS8 = ("북", "북동", "동", "남동", "남", "남서", "서", "북서")


def compass16(deg: float) -> str:
    return COMPASS16[round(deg / 22.5) % 16]


def compass8(deg: float) -> str:
    return COMPASS8[round(deg / 45) % 8]


def azimuth(a: BaseGeometry, b: BaseGeometry) -> float:
    return degrees(atan2(b.x - a.x, b.y - a.y)) % 360
