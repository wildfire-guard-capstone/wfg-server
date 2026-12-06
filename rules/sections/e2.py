from typing import Any

from rules.items.names import when

ANCHOR_IDS = {"p.75": "SM-p075", "p.76": "SM-p076", "p.79": "SM-p079"}


def _done(r: dict[str, Any]) -> str:
    if r["evacuated"]:
        return " (대피 완료)"
    done = [
        label
        for key, label in (("evac_order", "대피명령 내림"), ("pre_evac_done", "사전대피 완료"))
        if r[key]
    ]
    return f" ({' · '.join(done)})" if done else ""


def _rows(villages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in villages:
        groups.setdefault(when(r), []).append(r)
    rows = []
    for at, rs in groups.items():
        names = []
        notes = []
        for r in rs:
            mark = _done(r)
            mark += " (예상 시각 경과 — 새 화선 보고 필요)" if r["passed"] else ""
            names.append(f"**{r['name']}** {r['people']:,}명{mark}")
            if r["alert_sent_at"] and not r["evacuated"]:
                sent = f"{r['name']}는 {r['alert_sent_at']} 대피 문자가 나갔지만"
                notes.append(f"{sent} 대피 완료 보고가 없습니다.")
        text = f"{at}: {', '.join(names)}" + (". " + " ".join(notes) if notes else "")
        rows.append({"when": at, "text": text})
    return rows


def _action(n: int, topic: str, use: list[str], anchors: list[str]) -> dict[str, Any]:
    return {"type": "action", "id": f"E2-a{n}", "topic": topic, "use": use, "anchors": anchors}


def _section(title: str, action: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    listed = {"type": "list", "style": "bullet", "writer": "조립기", "rows": _rows(rows)}
    return {"title": title, "blocks": [action, listed]}


def e2_sections(e2: dict[str, Any]) -> dict[str, Any]:
    f = e2["facts"]
    sections: list[dict[str, Any]] = []
    if f["immediate"]:
        action = _action(
            1,
            "위험구역 마을 대피",
            ["immediate", "immediate_total", "jurisdiction"],
            ["p.75", "p.76", "p.79"],
        )
        sections.append(_section("1. 즉시 대피", action, f["immediate"]))
    if f["pre_evac"]:
        action = _action(
            2, "잠재 위험구역 사전대피", ["pre_evac", "sunset", "now_is_night"], ["p.75"]
        )
        sections.append(_section("2. 사전대피", action, f["pre_evac"]))
    anchors = [
        a for s in sections for b in s["blocks"] if b["type"] == "action" for a in b["anchors"]
    ]
    return {
        "sections": sections,
        "do_not_state": [w["field"] for w in e2["withheld"]],
        "anchor_basis": list(dict.fromkeys(ANCHOR_IDS[a] for a in anchors)),
    }
