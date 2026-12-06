from typing import Any

from rules.items.e1 import EDGE_LABEL, by_emd

LABELS = {
    "burning": "위험구역(이미 닿음)",
    "p5": "위험구역(5시간 안)",
    "p8": "잠재 위험구역(5~8시간)",
}


GROUPS = (
    ("1. 위험구역", "위험구역 설정", ("burning", "p5")),
    ("2. 잠재 위험구역", "잠재 위험구역 설정", ("p8",)),
)


def e1_sections(e1: dict[str, Any], bundles: dict[str, Any]) -> dict[str, Any]:
    v = bundles["villages"]
    sections: list[dict[str, Any]] = []
    for n, (title, topic, zones) in enumerate(GROUPS, 1):
        rows = [
            {"zone": z, "text": f"**{LABELS[z]}**: {by_emd(v[z], sep=', ')}"} for z in zones if v[z]
        ]
        if not rows:
            continue
        sections.append(
            {
                "title": title,
                "blocks": [
                    {
                        "type": "action",
                        "id": f"E1-a{n}",
                        "topic": topic,
                        "use": ["zones", "edge_only"],
                        "anchors": ["p.75"],
                    },
                    {"type": "list", "style": "bullet", "writer": "조립기", "rows": rows},
                ],
            }
        )
    if v["edge"] and sections:
        row = {"zone": "edge", "text": f"**{EDGE_LABEL}**: {by_emd(v['edge'], sep=', ')}"}
        sections[-1]["blocks"][-1]["rows"].append(row)
    return {
        "sections": sections,
        "do_not_state": [w["field"] for w in e1["withheld"]],
        "anchor_basis": ["SM-p075"],
    }
