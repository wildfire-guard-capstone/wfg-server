from typing import Any

from rules.context import Context
from rules.core.commander import LARGE_FIRE_HA, Commander, Level, Reason, ReasonKind
from rules.core.convert import num_text, p_from, p_until, round1

BASIS_COMMANDER = ["SM-p072"]
BASIS_AREA = ["SM-p114", "DEC-FDPA-a21-h01-02"]
BASIS_SPAN = ["LAW-FDPA-a34-h03-04"]
LEVEL_CODE = {Level.LOCAL: "sigungu", Level.SIDO: "sido", Level.NATIONAL: "national"}


def _reason(reason: Reason) -> dict[str, Any]:
    if reason.kind is ReasonKind.AREA:
        suffix = " 대형산불" if reason.threshold_ha == LARGE_FIRE_HA else ""
        text = f"피해면적 {num_text(reason.threshold_ha)} ha 이상{suffix}"
        return {"kind": "area", "ha": round1(reason.threshold_ha), "regions": [], "text": text}
    unit = "시 · 도" if reason.kind is ReasonKind.SPAN_SIDO else "시 · 군 · 구"
    text = f"2개 이상 {unit}에 걸침({' · '.join(reason.names)})"
    return {"kind": reason.kind.value, "ha": None, "regions": list(reason.names), "text": text}


def _commander(c: Commander) -> dict[str, Any]:
    return {
        "title": c.title,
        "level": LEVEL_CODE[c.level],
        "reasons": [_reason(r) for r in c.reasons],
    }


def _step(ctx: Context, p: int, c: Commander) -> dict[str, Any]:
    return {
        "p": p,
        "from": p_from(ctx.base_at, p),
        "until": p_until(ctx.base_at, p),
        **_commander(c),
    }


def commander_bundle(ctx: Context) -> dict[str, Any]:
    steps = [_step(ctx, p, c) for p, c in ctx.commander_steps]
    reasons = ctx.commander_now.reasons + ctx.commander_next.reasons
    reasons += tuple(r for _, c in ctx.commander_steps for r in c.reasons)
    basis = list(BASIS_COMMANDER)
    if any(r.kind is ReasonKind.AREA for r in reasons):
        basis += BASIS_AREA
    if any(r.kind is not ReasonKind.AREA for r in reasons):
        basis += BASIS_SPAN
    return {
        "reader": ctx.reader,
        "now": _commander(ctx.commander_now),
        "next": _commander(ctx.commander_next),
        "steps": steps,
        "basis": basis,
        "unknown": [],
    }
