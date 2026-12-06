from typing import Any

from rules.bundles.common import km
from rules.context import Context
from rules.core.places import Base
from rules.core.stage import LABEL, Stage

AIR_KM = {Stage.INITIAL: 50, Stage.STAGE1: 100, Stage.STAGE2: None}
BASIS = ["NOTI-MOBL-t0-p1", "NOTI-MOBL-t0-p2"]
UNKNOWN_FIXED = [{"field": "추가 투입 대수와 배치 위치", "reason": "산정 기준 없음"}]


def _scope(ctx: Context, stage: Stage, home: str, sido: str) -> dict[str, Any]:
    if stage is Stage.STAGE1:
        extra = {
            "kind": "neighbors",
            "names": list(ctx.inputs.neighbors.get(home, [])),
            "share": "50% 이내",
        }
    elif stage is Stage.STAGE2:
        extra = {"kind": "sido", "names": [sido], "share": "100%"}
    else:
        extra = {"kind": "none", "names": [], "share": None}
    radius = AIR_KM[stage]
    return {
        "stage": LABEL[stage],
        "ground": {"home": {"name": home, "share": "100%"}, "extra": extra},
        "air": {"kind": "national" if radius is None else "radius", "km": radius},
    }


def _in_scope(ctx: Context, base: Base, scope: dict[str, Any]) -> bool:
    if base.kind.endswith("헬기"):
        radius = scope["air"]["km"]
        return radius is None or ctx.inputs.ignition.distance(base.geom) <= radius * 1000
    ground = scope["ground"]
    if base.sigungu == ground["home"]["name"]:
        return True
    extra = ground["extra"]
    if extra["kind"] == "neighbors":
        return base.sigungu in extra["names"]
    return extra["kind"] == "sido" and base.sido in extra["names"]


def mobilization_bundle(ctx: Context) -> dict[str, Any]:
    home, sido = ctx.span_now.sigungu[0], ctx.span_now.sido[0]
    now = _scope(ctx, ctx.stage_now.stage, home, sido)
    p5 = _scope(ctx, ctx.stage_p5.stage, home, sido)
    bases = []
    for b in ctx.inputs.bases:
        first = "now" if _in_scope(ctx, b, now) else ("p5" if _in_scope(ctx, b, p5) else None)
        if first is None:
            continue
        bases.append(
            {
                "name": b.name,
                "kind": b.kind,
                "sigungu": b.sigungu,
                "jurisdiction": "관할" if {home, sido} & set(b.coverage) else "응원",
                "first_scope": first,
                "km": km(ctx.inputs.ignition, b.geom),
                "available": {"helicopters": b.helicopters, "vehicles": b.vehicles},
                "deployed": {
                    "helicopters": b.deployed_helicopters,
                    "vehicles": b.deployed_vehicles,
                },
            }
        )
    bases.sort(key=lambda r: (r["km"], r["name"]))
    unknown = [dict(u) for u in UNKNOWN_FIXED]
    if any(None in r["available"].values() for r in bases):
        unknown.append({"field": "기지별 부를 수 있는 대수 일부", "reason": "자원 상태 자료 없음"})
    return {
        "home": home,
        "now": now,
        "p5": p5,
        "bases": bases,
        "basis": list(BASIS),
        "unknown": unknown,
    }
