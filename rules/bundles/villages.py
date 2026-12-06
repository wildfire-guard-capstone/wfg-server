from dataclasses import asdict
from typing import Any

from rules.bundles.common import village_timing
from rules.context import Context
from rules.core.convert import Zone, zone_of
from rules.core.villages import EdgeOnly, Reached, VillageField

P5, P8 = 5, 8


def admin_rows(ctx: Context, reached: Reached) -> list[dict[str, Any]]:
    return [
        {
            "id": a.admin.id,
            "name": a.admin.name,
            "zone": zone_of(a.p).value,
            "first_p": a.p,
            "houses": a.houses,
            "hall": a.admin.hall_name,
        }
        for a in reached.reached_admin
        if a.p is not None
    ]


def _houses(reached: Reached) -> dict[str, Any]:
    c = reached.houses_by_p
    return {
        "total": reached.houses,
        "p5": c[P5] if c else None,
        "p8": c[P8] if c else None,
        "by": "리 경계",
    }


def _village(ctx: Context, reached: Reached) -> dict[str, Any]:
    v = reached.village
    return {
        "id": v.id,
        "name": v.name,
        "emd": v.emd,
        "sigungu": v.sigungu,
        **village_timing(ctx, reached),
        "boundary_p": reached.boundary_p,
        "population": reached.population,
        "pop65_est": reached.pop65_est,
        "houses": _houses(reached),
        "admin_villages": admin_rows(ctx, reached),
        "field": asdict(ctx.field.get(v.id, VillageField())),
    }


def _edge(ctx: Context, e: EdgeOnly) -> dict[str, Any]:
    v = e.village
    return {
        "id": v.id,
        "name": v.name,
        "emd": v.emd,
        "sigungu": v.sigungu,
        "boundary_p": e.boundary_p,
        "boundary_zone": zone_of(e.boundary_p).value,
        "houses": e.houses,
        "population": v.population,
        "field": asdict(ctx.field.get(v.id, VillageField())),
    }


def _total(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {"count": len(rows), "population": sum(r["population"] for r in rows)}


def _unknown(ctx: Context) -> list[dict[str, str]]:
    unknown = [{"field": "장애인 · 어린이 인원", "reason": "리 단위 자료 없음"}]
    for r in ctx.villages:
        if len(r.admin) >= 2 and not r.zoned:
            field = f"{r.village.name} 행정리 {len(r.admin)}곳 중 불이 닿는 곳"
            unknown.append({"field": field, "reason": "마을 구역(회관 위치) 자료 없음"})
    return unknown


def villages_bundle(ctx: Context) -> dict[str, Any]:
    groups: dict[Zone, list[dict[str, Any]]] = {z: [] for z in Zone}
    for r in ctx.villages:
        groups[zone_of(r.p)].append(_village(ctx, r))
    burning, p5, p8 = groups[Zone.BURNING], groups[Zone.P5], groups[Zone.P8]
    edge = [_edge(ctx, e) for e in ctx.edge_villages]
    return {
        "burning": burning,
        "p5": p5,
        "p8": p8,
        "edge": edge,
        "totals": {
            "burning": _total(burning),
            "p5": _total(p5),
            "within_p5": _total(burning + p5),
            "p8": _total(p8),
            "edge": _total(edge),
        },
        "unknown": _unknown(ctx),
    }
