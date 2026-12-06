from typing import Any

from shapely.geometry.base import BaseGeometry

from rules.bundles.common import reach_timing, village_at, village_names
from rules.context import Context
from rules.core.convert import Zone
from rules.core.places import Place
from rules.core.villages import AdminReached, near_p

UNKNOWN_FIXED = [
    {"field": "정원 · 현원", "reason": "자료 기준일 숫자라 넘기지 않음"},
    {"field": "필요한 이송 차량 수", "reason": "산정 기준 없음"},
]


def facility_reach(
    ctx: Context, f: Place
) -> tuple[int | None, bool, BaseGeometry, AdminReached | None]:
    p, touched = near_p(f.geom, ctx.inputs.ranges)
    reached = ctx.village_by_id.get(f.village_id)
    if reached is None:
        return p, touched, f.geom, None
    admin = reached.admin_at(f.geom)
    if admin is not None:
        unit, unit_touched, area = admin.p, admin.touched, admin.admin.geom
    else:
        unit, unit_touched = (None, False) if reached.by_admin else (reached.p, True)
        area = reached.village.geom
    if unit is not None and (p is None or unit < p):
        return unit, unit_touched, area, admin
    return p, touched, f.geom, admin


def vulnerable_bundle(ctx: Context) -> dict[str, Any]:
    names = village_names(ctx)
    rows = []
    unknown = [dict(u) for u in UNKNOWN_FIXED]
    for f in ctx.inputs.vulnerable:
        p, touched, place, admin = facility_reach(ctx, f)
        if p is None:
            continue
        zoned = admin is not None and ctx.village_by_id[f.village_id].zoned
        village, emd = names.get(f.village_id) or village_at(ctx, f.geom) or (None, None)
        rows.append(
            {
                "id": f.id,
                "name": f.name,
                "kind": f.kind,
                "village": village,
                "admin_village": admin.admin.name if zoned else None,
                "emd": emd,
                **reach_timing(ctx, p, touched, [place]),
                "daytime_only": f.daytime_only,
            }
        )
        if f.kind is None:
            unknown.append({"field": f"{f.name} 종류", "reason": "자료 없음"})
    rows.sort(key=lambda r: (r["first_p"], r["village"] or "", r["name"]))
    within = [r for r in rows if r["zone"] != Zone.P8.value]
    return {
        "in_range": rows,
        "counts": {
            "within_p5": len(within),
            "p8": len(rows) - len(within),
            "daytime_only": sum(r["daytime_only"] for r in rows),
        },
        "basis": ["SM-p075", "SM-p079", "SM-p084"],
        "unknown": unknown,
    }
