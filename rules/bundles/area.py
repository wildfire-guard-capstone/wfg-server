from typing import Any

from rules.bundles.common import MAX_P
from rules.context import Context
from rules.core.area import first_over
from rules.core.commander import LARGE_FIRE_HA, NATIONAL_HA
from rules.core.convert import p_until, round1
from rules.core.stage import next_area_threshold


def area_bundle(ctx: Context) -> dict[str, Any]:
    area_now = ctx.areas_ha[0]
    slices = [(p, ctx.areas_ha[p]) for p in range(1, MAX_P + 1)]
    thresholds = {
        t for t in (next_area_threshold(ctx.stage_now.stage), LARGE_FIRE_HA, NATIONAL_HA) if t
    }
    crossings = first_over(area_now, slices, thresholds)
    return {
        "now_ha": round1(area_now),
        "slices": [
            {"p": p, "until": p_until(ctx.base_at, p), "ha": round1(ha)} for p, ha in slices
        ],
        "first_over": [
            {
                "ha": round1(c.threshold_ha),
                "p": c.p,
                "until": p_until(ctx.base_at, c.p),
                "area_ha": round1(c.area_ha),
            }
            for c in crossings
        ],
        "unknown": [],
    }
