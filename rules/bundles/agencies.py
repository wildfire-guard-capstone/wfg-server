from typing import Any

from rules.bundles.common import km
from rules.context import Context
from rules.core.regions import spanned


def _station(ctx: Context, places, kind: str, sigungu: str) -> str | None:
    names = sorted(p.name for p in places if p.kind == kind and p.sigungu == sigungu)
    return names[0] if names else None


def agencies_bundle(ctx: Context) -> dict[str, Any]:
    inp = ctx.inputs
    unknown = [{"field": "한국전력공사 담당 사업소", "reason": "정보 없음"}]
    rows = []
    for sg in spanned(inp.ranges[8], inp.sigungu):
        fire = _station(ctx, inp.fire_stations, "소방서", sg)
        police = _station(ctx, inp.police, "경찰서", sg)
        for label, value in (("소방서", fire), ("경찰서", police)):
            if value is None:
                unknown.append({"field": f"{sg} 관할 {label}", "reason": "자료 없음"})
        rows.append({"sigungu": sg, "fire": fire, "police": police, "health": f"{sg}보건소"})
    home, sido = ctx.span_now.sigungu[0], ctx.span_now.sido[0]
    near = {home, *inp.neighbors.get(home, [])}
    medical = sorted(
        (
            {"name": h.name, "sigungu": h.sigungu, "grade": None, "km": km(inp.ignition, h.geom)}
            for h in inp.hospitals
            if h.emergency and h.sigungu in near
        ),
        key=lambda r: (r["km"], r["name"]),
    )
    if medical:
        unknown.append({"field": "응급의료기관 지정 등급", "reason": "자료 없음"})
    return {
        "home": home,
        "sido": sido,
        "by_sigungu": rows,
        "emergency_medical": medical,
        "unknown": unknown,
    }
