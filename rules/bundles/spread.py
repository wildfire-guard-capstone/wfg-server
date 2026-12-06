from typing import Any

from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from rules.bundles.common import village_timing
from rules.context import Context
from rules.core.convert import round1
from rules.core.direction import azimuth, compass8


def _parts(g: BaseGeometry) -> list[BaseGeometry]:
    return list(getattr(g, "geoms", [g]))


def main_fire(p0: BaseGeometry, p5: BaseGeometry) -> tuple[BaseGeometry, list[BaseGeometry]]:
    parts = _parts(p5)
    main = [g for g in parts if g.intersects(p0)]
    if not main:
        return p5, []
    other = [g for g in parts if not g.intersects(p0)]
    return unary_union(main), other


def spread_bundle(ctx: Context) -> dict[str, Any]:
    p0, p5 = ctx.inputs.ranges[0], ctx.inputs.ranges[5]
    main, other = main_fire(p0, p5)
    start, end = p0.centroid, main.centroid
    dist = start.distance(end)
    unknown = []
    if dist == 0:
        unknown.append({"field": "주 확산 방향", "reason": "현재 화선 중심과 P5 중심이 같음"})
    ahead = [r for r in ctx.villages if r.p >= 1]
    first = min((r.p for r in ahead), default=None)
    next_villages = []
    for r in ahead:
        if r.p != first:
            continue
        admin = [a.admin.name for a in r.reached_admin]
        next_villages.append(
            {
                "name": r.village.name,
                "admin_villages": admin,
                "emd": r.village.emd,
                **village_timing(ctx, r),
            }
        )
    return {
        "dir": None if dist == 0 else compass8(azimuth(start, end)),
        "from": "발화점" if p0.area == 0 else "현재 화선 중심",
        "to": "P5 중 현재 화선에서 자라는 조각의 중심",
        "km": round1(dist / 1000),
        "separate": {
            "count": len(other),
            "ha_p5": round1(sum(g.area for g in other) / 1e4),
        },
        "next_villages": next_villages,
        "unknown": unknown,
    }
