from typing import Any

from rules.context import Context

ORDER = {"set": 0, "go": 1}


def _change(prev: str | None, now: str) -> str:
    if prev is None:
        return "new"
    if ORDER[now] > ORDER[prev]:
        return "up"
    return "down" if ORDER[now] < ORDER[prev] else "same"


def alerts_bundle(ctx: Context) -> dict[str, Any]:
    areas: dict[tuple[str, str], dict[str, Any]] = {}
    for r in ctx.villages:
        v = r.village
        empty = {"sigungu": v.sigungu, "emd": v.emd, "villages": [], "go": False}
        a = areas.setdefault((v.sigungu, v.emd), empty)
        a["villages"].append(v.name)
        a["go"] |= r.p <= 5
    prev = {(sg, emd): level for sg, emd, level in ctx.inputs.prev_alerts}
    rows = []
    for key, a in areas.items():
        level = "go" if a["go"] else "set"
        rows.append(
            {
                "sigungu": a["sigungu"],
                "emd": a["emd"],
                "level": level,
                "villages": a["villages"],
                "change": _change(prev.get(key), level),
                "prev": prev.get(key),
            }
        )
    removed = [
        {"sigungu": sg, "emd": emd, "prev": level}
        for (sg, emd), level in prev.items()
        if (sg, emd) not in areas
    ]
    names = {v.id: v for v in ctx.inputs.villages}
    log = [
        {"village": names[vid].name, "emd": names[vid].emd, "at": f.alert_at, "kind": "대피 문자"}
        for vid, f in ctx.inputs.field.items()
        if f.alert_at and vid in names
    ]
    log.sort(key=lambda x: (x["at"], x["village"]))
    return {
        "areas": rows,
        "removed": removed,
        "log": log,
        "basis": ["SM-p076"],
        "unknown": [],
    }
