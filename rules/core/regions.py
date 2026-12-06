from collections.abc import Sequence
from dataclasses import dataclass

from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class Region:
    name: str
    geom: BaseGeometry


def spanned(area: BaseGeometry, regions: Sequence[Region]) -> list[str]:
    hits = []
    for region in regions:
        if not region.geom.intersects(area):
            continue
        overlap = region.geom.intersection(area).area
        if area.area > 0 and overlap <= 0:
            continue
        hits.append((overlap, region.name))
    hits.sort(key=lambda hit: (-hit[0], hit[1]))
    return [name for _, name in hits]
