from typing import Any

MISSING = ("관할 소방서", "관할 경찰서")
GRADE = "응급의료기관 지정 등급"


def jurisdiction(bundles: dict[str, Any]) -> dict[str, Any]:
    ag = bundles["agencies"]
    return {"sido": ag["sido"], "by_sigungu": [dict(r) for r in ag["by_sigungu"]]}


def jurisdiction_unknown(bundles: dict[str, Any]) -> list[dict[str, str]]:
    return [dict(u) for u in bundles["agencies"]["unknown"] if u["field"].endswith(MISSING)]


def hospitals(bundles: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"name": h["name"], "sigungu": h["sigungu"], "km": h["km"]}
        for h in bundles["agencies"]["emergency_medical"]
    ]


def hospitals_unknown(bundles: dict[str, Any]) -> list[dict[str, str]]:
    return [dict(u) for u in bundles["agencies"]["unknown"] if u["field"] == GRADE]
