from datetime import timedelta
from typing import Any

from rules.context import Context
from rules.core.convert import clock, round1
from rules.core.direction import compass16

HOURS = range(0, 9)
UNKNOWN_FIXED = [
    {"field": "최대순간풍속", "reason": "단기예보 · 시연 AWS 파일에 없음"},
    {"field": "헬기 운항 가능 여부", "reason": "운항 기준 없음"},
    {"field": "시정 · 기상특보", "reason": "받지 않음"},
    {"field": "풍향 급변", "reason": "기준 없음"},
]


def weather_bundle(ctx: Context) -> dict[str, Any]:
    inp = ctx.inputs
    missing = [h for h in HOURS if inp.wind_ms.get(h) is None or inp.wind_deg.get(h) is None]
    if missing:
        raise ValueError(f"풍향 · 풍속 값이 없는 시간: {missing}")
    hourly = [
        {
            "h": h,
            "at": clock(ctx.base_at + timedelta(hours=h), ctx.base_at),
            "dir": compass16(inp.wind_deg[h]),
            "deg": round(inp.wind_deg[h]),
            "ms": round1(inp.wind_ms[h]),
        }
        for h in HOURS
    ]
    top = max(r["ms"] for r in hourly)
    at_top = [r for r in hourly if r["ms"] == top]
    now = hourly[0]
    return {
        "now": {
            "dir": now["dir"],
            "deg": now["deg"],
            "ms": now["ms"],
            "temp_c": inp.temp_c,
            "rh_pct": inp.rh_pct,
        },
        "mean_0_5_ms": round1(ctx.wind.mean_0_5_ms),
        "hourly": hourly,
        "max": {"ms": top, "dir": at_top[0]["dir"], "hours": [r["at"] for r in at_top]},
        "basis": ["SM-p073"],
        "unknown": [dict(u) for u in UNKNOWN_FIXED],
    }
