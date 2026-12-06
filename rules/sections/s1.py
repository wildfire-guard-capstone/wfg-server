from typing import Any

TITLE_STAGE, TITLE_COMMAND = "1. 대응단계 판단·격상 검토", "2. 지휘권 인계"

ANCHOR_IDS = {
    "p.72": "SM-p072",
    "p.73": "SM-p073",
    "p.91": "SM-p091",
    "p.114": "SM-p114",
    "시행령 제21조①": "DEC-FDPA-a21-h01-02",
    "시행령 제21조②": "DEC-FDPA-a21-h01-02",
    "법 제34조②": "LAW-FDPA-a34-h03-04",
}
REASON_ANCHORS = {
    "area": ["p.114", "시행령 제21조①", "시행령 제21조②"],
    "span_sigungu": ["법 제34조②"],
    "span_sido": ["법 제34조②"],
}


def _action(n: int, topic: str, use: list[str], anchors: list[str]) -> dict[str, Any]:
    return {"type": "action", "id": f"S1-a{n}", "topic": topic, "use": use, "anchors": anchors}


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def s1_sections(s1: dict[str, Any], bundles: dict[str, Any]) -> dict[str, Any]:
    facts = s1["facts"]
    blocks = [_action(1, "현재 기준 단계", ["now", "change"], ["p.73", "p.91"])]
    if s1["status"] == "escalation_expected":
        use = ["p5", "area"] if "area" in bundles["stage"]["p5"]["decided_by"] else ["p5"]
        blocks.append(_action(2, "5시간 뒤 단계", use, ["p.73", "p.91"]))
    commander = facts["commander"]
    sides = [commander["now"], commander["next"], *commander["steps"]]
    kinds = [r["kind"] for side in sides for r in side["reasons"]]
    anchors = _unique(["p.72"] + [a for k in kinds for a in REASON_ANCHORS[k]])
    sections = [
        {"title": TITLE_STAGE, "blocks": blocks},
        {
            "title": TITLE_COMMAND,
            "blocks": [_action(3, "지휘권자", ["commander", "area"], anchors)],
        },
    ]
    do_not_state = [w["field"] for w in s1["withheld"]]
    used = [a for sec in sections for b in sec["blocks"] for a in b["anchors"]]
    anchor_basis = _unique([ANCHOR_IDS[a] for a in used])
    return {"sections": sections, "do_not_state": do_not_state, "anchor_basis": anchor_basis}
