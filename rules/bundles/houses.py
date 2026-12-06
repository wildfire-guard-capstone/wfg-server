from typing import Any

from rules.context import Context
from rules.core.facility import count_in


def houses_bundle(ctx: Context) -> dict[str, Any]:
    p5 = ctx.inputs.ranges[5]
    by_village = []
    for r in ctx.villages:
        n = count_in(r.village.geom.intersection(p5), ctx.inputs.houses)
        if n:
            by_village.append({"village": r.village.name, "emd": r.village.emd, "houses": n})
    return {
        "is_minimum": ctx.facility.is_minimum,
        "within_p5": {"total": ctx.facility.houses, "by_village": by_village},
        "unknown": [],
    }
