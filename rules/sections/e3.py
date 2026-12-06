from typing import Any

from rules.items.e3 import place
from rules.items.names import when

ANCHOR_IDS = {"p.75": "SM-p075", "p.79": "SM-p079", "p.84": "SM-p084", "p.95": "SM-p095"}


def _rows(facilities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in facilities:
        groups.setdefault((when(r), place(r)), []).append(r)
    rows = []
    for (at, village), rs in groups.items():
        names = ", ".join(f"{r['name']}({r['kind'] or '종류 모름'})" for r in rs)
        rows.append({"village": village, "text": f"{at}, **{village}**: {names}"})
    return rows


def _action(n: int, topic: str, use: list[str], anchors: list[str], **extra: Any) -> dict[str, Any]:
    return {
        "type": "action",
        "id": f"E3-a{n}",
        "topic": topic,
        "use": use,
        "anchors": anchors,
        **extra,
    }


def e3_sections(e3: dict[str, Any]) -> dict[str, Any]:
    f = e3["facts"]
    sections = []
    if f["immediate"]:
        blocks = [
            _action(1, "위험구역 시설", ["immediate"], ["p.79", "p.84"]),
            {"type": "list", "style": "bullet", "writer": "조립기", "rows": _rows(f["immediate"])},
        ]
        if f["daytime_only_count"]:
            blocks.append(
                _action(
                    2,
                    "낮에만 운영하는 시설",
                    ["daytime_only_count", "weekday", "now_is_night"],
                    [],
                    kind="check",
                )
            )
        sections.append({"title": "1. 우선 대피", "blocks": blocks})
    if f["pre_evac"]:
        sections.append(
            {
                "title": "2. 사전대피",
                "blocks": [
                    _action(3, "잠재 위험구역 시설", ["pre_evac"], ["p.75"]),
                    {
                        "type": "list",
                        "style": "bullet",
                        "writer": "조립기",
                        "rows": _rows(f["pre_evac"]),
                    },
                ],
            }
        )
    sections.append(
        {
            "title": "3. 이송",
            "blocks": [
                _action(4, "거주자 이송", ["jurisdiction", "hospitals"], ["p.95"], see="E6")
            ],
        }
    )
    anchors = [
        a for s in sections for b in s["blocks"] if b["type"] == "action" for a in b["anchors"]
    ]
    return {
        "sections": sections,
        "do_not_state": [w["field"] for w in e3["withheld"]],
        "anchor_basis": list(dict.fromkeys(ANCHOR_IDS[a] for a in anchors)),
    }
