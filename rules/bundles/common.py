from collections.abc import Sequence
from typing import Any

from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry
from shapely.ops import linemerge

from rules.context import Context
from rules.core.convert import p_from, p_time, p_until, round1, zone_of
from rules.core.places import Place
from rules.core.sun import is_night
from rules.core.villages import Reached

MAX_P = 8


def timing(ctx: Context, p: int) -> dict[str, Any]:
    t = p_time(ctx.base_at, p)
    night = is_night(t, *ctx.site) or (p > 0 and is_night(p_time(ctx.base_at, p - 1), *ctx.site))
    return {
        "first_p": p,
        "zone": zone_of(p).value,
        "from": p_from(ctx.base_at, p),
        "until": p_until(ctx.base_at, p),
        "passed": p > 0 and t < ctx.generated_at,
        "night": night,
    }


def reach_timing(
    ctx: Context, p: int, touched: bool, places: Sequence[BaseGeometry]
) -> dict[str, Any]:
    row = timing(ctx, p) | {"touched": touched}
    if touched:
        return row
    area = ctx.inputs.ranges[p]
    return row | {
        "from": None,
        "night": is_night(p_time(ctx.base_at, p), *ctx.site),
        "approach_km": max(0.1, min(km(g, area) for g in places)),
    }


def village_timing(ctx: Context, r: Reached) -> dict[str, Any]:
    zones = [a.admin.geom for a in r.admin if a.p is not None and a.admin.geom is not None]
    return reach_timing(ctx, r.p, r.touched, zones)


def km(a: BaseGeometry, b: BaseGeometry) -> float:
    return round1(a.distance(b) / 1000)


def nearest(target: BaseGeometry, places: Sequence[Place], kind: str) -> Place | None:
    pool = [p for p in places if p.kind == kind]
    return min(pool, key=lambda p: p.geom.distance(target), default=None)


def village_names(ctx: Context) -> dict[int, tuple[str, str]]:
    return {v.id: (v.name, v.emd) for v in ctx.inputs.villages}


def village_at(ctx: Context, point: BaseGeometry) -> tuple[str, str] | None:
    for v in ctx.inputs.villages:
        if v.geom.intersects(point):
            return v.name, v.emd
    return None


def line_ends(part: BaseGeometry, line: BaseGeometry) -> tuple[Point, Point]:
    merged = linemerge(part) if part.geom_type == "MultiLineString" else part
    pieces = getattr(merged, "geoms", [merged])
    points = [Point(c) for g in pieces for c in (g.coords[0], g.coords[-1])]
    points.sort(key=line.project)
    return points[0], points[-1]
