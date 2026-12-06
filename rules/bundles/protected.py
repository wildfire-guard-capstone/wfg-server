from typing import Any

from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry

from rules.bundles.common import km, line_ends, nearest, timing, village_at, village_names
from rules.context import Context
from rules.core.convert import round1
from rules.core.places import Place, PowerLine
from rules.core.reach import first_p

EXCLUDED_SUBSTATION = ("태양광",)
UNKNOWN_FIXED = [
    {"field": "군사시설", "reason": "위치 정보 없음"},
    {"field": "중요 산림자원", "reason": "위치 정보 없음"},
]


def _end_village(ctx: Context, point: Point) -> str:
    hit = village_at(ctx, point)
    if hit is not None:
        return hit[0]
    return min(ctx.inputs.villages, key=lambda v: v.geom.distance(point)).name


def _touched(ctx: Context, part: BaseGeometry) -> set[str]:
    if part.is_empty:
        return set()
    return {v.name for v in ctx.inputs.villages if v.geom.intersection(part).length > 0}


def _power(ctx: Context, line: PowerLine, p: int) -> dict[str, Any]:
    p5, p8 = ctx.inputs.ranges[5], ctx.inputs.ranges[8]
    part5, part8 = line.geom.intersection(p5), line.geom.intersection(p8)
    named = part5 if part5.length > 0 else part8
    a, b = (_end_village(ctx, pt) for pt in line_ends(named, line.geom))
    span = a if a == b else f"{a}~{b}"
    adds = sorted(_touched(ctx, part8) - _touched(ctx, part5))
    return {
        "id": line.id,
        "name": f"{line.voltage_kv} kV 송전선 {span} 구간",
        "voltage_kv": line.voltage_kv,
        **timing(ctx, p),
        "km_p5": round1(part5.length / 1000),
        "km_p8": round1(part8.length / 1000),
        "p8_adds": adds,
    }


def _point(ctx: Context, f: Place, p: int, with_police: bool) -> dict[str, Any]:
    names = village_names(ctx)
    village, emd = names.get(f.village_id) or village_at(ctx, f.geom) or (None, None)
    row = {"id": f.id, "name": f.name, "kind": f.kind, "village": village, "emd": emd}
    row.update(timing(ctx, p))
    if with_police:
        station = nearest(f.geom, ctx.inputs.police, "경찰서")
        row["police"] = (
            None if station is None else {"name": station.name, "km": km(f.geom, station.geom)}
        )
    return row


def _reached_points(ctx: Context, places, with_police: bool = False) -> list[dict[str, Any]]:
    rows = []
    for f in places:
        p = first_p(f.geom, ctx.inputs.ranges)
        if p is not None:
            rows.append(_point(ctx, f, p, with_police))
    return sorted(rows, key=lambda r: (r["first_p"], r["name"]))


def protected_bundle(ctx: Context) -> dict[str, Any]:
    inp = ctx.inputs
    lines = []
    for line in inp.power_lines:
        p = first_p(line.geom, inp.ranges)
        if p is not None:
            lines.append(_power(ctx, line, p))
    lines.sort(key=lambda r: (r["first_p"], r["name"]))
    subs = [s for s in inp.substations if s.kind not in EXCLUDED_SUBSTATION]
    temples = _reached_points(ctx, inp.temples, with_police=True)
    heritage = _reached_points(ctx, inp.heritage, with_police=True)
    unknown = [dict(u) for u in UNKNOWN_FIXED]
    if temples:
        unknown.append({"field": "사찰 소장 문화유산의 지정 여부", "reason": "정보 없음"})
    return {
        "power_lines": lines,
        "substations": _reached_points(ctx, subs),
        "temples": temples,
        "heritage": {"total": len(inp.heritage), "in_p8": len(heritage), "items": heritage},
        "basis": ["SM-p077", "SM-p079", "SM-p095"],
        "unknown": unknown,
    }
