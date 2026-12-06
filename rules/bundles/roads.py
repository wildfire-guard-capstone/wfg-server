from typing import Any

from shapely.ops import linemerge, unary_union

from rules.bundles.common import km, line_ends, nearest, timing, village_at
from rules.context import Context
from rules.core.convert import round1
from rules.core.places import RoadPiece
from rules.core.reach import first_p, touches

MAJOR = ("motorway", "trunk", "primary", "secondary", "tertiary")


def _grade(piece: RoadPiece) -> str:
    return piece.grade.removesuffix("_link")


def _road_name(piece: RoadPiece) -> str:
    if _grade(piece) == "motorway" and piece.name:
        return piece.name
    if piece.ref and piece.name:
        return f"{piece.ref}호선({piece.name})"
    return f"{piece.ref}호선" if piece.ref else (piece.name or "이름 없는 도로")


def _ends_name(ctx: Context, part, motorway: bool) -> tuple[str, bool]:
    a, b = sorted(line_ends(part, part), key=lambda pt: (pt.x, pt.y))
    if motorway and ctx.inputs.junctions:
        names = [min(ctx.inputs.junctions, key=lambda j: j.geom.distance(pt)).name for pt in (a, b)]
        known = True
    else:
        names = [(village_at(ctx, pt) or ("?", ""))[0] for pt in (a, b)]
        known = not motorway
    return (names[0] if names[0] == names[1] else f"{names[0]}~{names[1]}"), known


def roads_bundle(ctx: Context) -> dict[str, Any]:
    p5 = ctx.inputs.ranges[5]
    groups: dict[str, list[RoadPiece]] = {}
    for piece in ctx.inputs.roads:
        if _grade(piece) in MAJOR and touches(piece.geom, p5):
            groups.setdefault(piece.ref or piece.name or f"id:{piece.id}", []).append(piece)
    sections: dict[tuple[str, str], dict[str, Any]] = {}
    missing_junctions = False
    for pieces in groups.values():
        union = unary_union([pc.geom.intersection(p5) for pc in pieces])
        merged = linemerge(union) if union.geom_type == "MultiLineString" else union
        head = pieces[0]
        motorway = _grade(head) == "motorway"
        for part in getattr(merged, "geoms", [merged]):
            if part.length == 0:
                continue
            p = first_p(part, ctx.inputs.ranges)
            ends, known = _ends_name(ctx, part, motorway)
            missing_junctions |= not known
            station = nearest(part, ctx.inputs.police, "경찰서")
            row = {
                "road": _road_name(head),
                "ref": head.ref,
                "grade": _grade(head),
                "section": ends,
                **timing(ctx, p),
                "km": round1(part.length / 1000),
                "police": None
                if station is None
                else {"name": station.name, "km": km(part, station.geom)},
            }
            key = (row["road"], row["section"])
            old = sections.get(key)
            if old is None or row["first_p"] < old["first_p"]:
                row["km"] = max(row["km"], old["km"]) if old else row["km"]
                sections[key] = row
            else:
                old["km"] = max(old["km"], row["km"])
    rows = sorted(sections.values(), key=lambda r: (r["first_p"], r["road"], r["section"]))
    unknown = []
    if missing_junctions:
        unknown.append({"field": "고속도로 나들목 이름", "reason": "자료 없음(리 이름으로 씀)"})
    return {"sections": rows, "basis": ["SM-p079", "SM-p083"], "unknown": unknown}
