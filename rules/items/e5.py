from typing import Any

from rules.items.jurisdiction import jurisdiction, jurisdiction_unknown
from rules.items.names import label_of

ID, NAME = "E5", "재난문자·방송 전파"
CHANGED = ("new", "up")


def e5_input(bundles: dict[str, Any]) -> dict[str, Any] | None:
    al = bundles["alerts"]
    if not al["areas"]:
        return None
    v = bundles["villages"]
    labels = {(r["emd"], r["name"]): label_of(r) for z in ("burning", "p5", "p8") for r in v[z]}
    areas = [
        {
            "sigungu": a["sigungu"],
            "emd": a["emd"],
            "stage": a["level"],
            "villages": [labels.get((a["emd"], n), n) for n in a["villages"]],
            "change": a["change"],
            "prev": a["prev"],
        }
        for a in al["areas"]
    ]
    changed = any(a["change"] in CHANGED for a in areas)
    return {
        "id": ID,
        "name": NAME,
        "status": "changed" if changed else "unchanged",
        "finding": _finding(areas, al["removed"]),
        "facts": {
            "areas": areas,
            "removed": al["removed"],
            "alert_log": al["log"],
            "jurisdiction": jurisdiction(bundles),
        },
        "targets": [],
        "withheld": [{"field": "문안", "reason": "사람이 작성"}] + jurisdiction_unknown(bundles),
        "rule_basis": al["basis"],
    }


def by_stage(areas: list[dict[str, Any]], stage: str) -> str:
    return ", ".join(
        f"{a['emd']} {' · '.join(a['villages'])}" for a in areas if a["stage"] == stage
    )


def _finding(areas: list[dict[str, Any]], removed: list[dict[str, Any]]) -> str:
    parts = []
    for stage, label in (("go", "Go"), ("set", "Set")):
        listed = by_stage(areas, stage)
        if listed:
            parts.append(f"{label}: {listed}")
    if all(a["change"] == "new" for a in areas) and not removed:
        parts.append("바뀐 곳: 모두 새로 들어옴")
    else:
        moved = [
            f"{a['emd']}({a['prev'] or '없음'} → {a['stage']})"
            for a in areas
            if a["change"] != "same"
        ]
        moved += [f"{r['emd']}({r['prev']} → 범위 밖)" for r in removed]
        if moved:
            parts.append(f"바뀐 곳: {' · '.join(moved)}")
    return " / ".join(parts)
