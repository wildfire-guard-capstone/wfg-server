from typing import Any

from rules.items.names import when

ANCHOR_IDS = {"p.75": "SM-p075", "p.79": "SM-p079", "p.95": "SM-p095"}


def _sites(sites: list[dict[str, Any]]) -> str:
    parts = []
    for s in sites:
        cap = "수용 인원 모름" if s["capacity"] is None else f"수용 {s['capacity']:,}명"
        mark = ", 예외: 8시간 안" if s["safety"] == "exception" else ""
        parts.append(f"{s['name']}({s['km']} km, {cap}{mark})")
    return " 또는 ".join(parts)


def _row(r: dict[str, Any]) -> dict[str, Any]:
    people = f"{r['people']:,}명"
    if r["zone"] == "p8" and r["elderly"] is not None:
        people += f" · 65세 이상 {r['elderly']:,}명"
    o = r["origin"]
    if o["kind"] == "회관" and o["name"]:
        people += f" · 거리는 {o['name']}에서"
    head = f"**{r['village']}** {people} · {when(r)}"
    if r["no_options"]:
        return {"village": r["village"], "text": f"{head}: 쓸 수 있는 대피소 후보 없음"}
    parts = []
    if r["village_sites"]:
        parts.append(f"먼저 모일 곳 {_sites(r['village_sites'])}")
    if r["hub_sites"]:
        parts.append(f"머물 곳 {_sites(r['hub_sites'])}")
    return {"village": r["village"], "text": f"{head}: {' · '.join(parts)}"}


def _action(n: int, topic: str, use: list[str], anchors: list[str], **extra: Any) -> dict[str, Any]:
    return {
        "type": "action",
        "id": f"E4-a{n}",
        "topic": topic,
        "use": use,
        "anchors": anchors,
        **extra,
    }


def e4_sections(e4: dict[str, Any]) -> dict[str, Any]:
    f = e4["facts"]
    risk = [r for r in f["shelters"] if r["zone"] != "p8"]
    potential = [r for r in f["shelters"] if r["zone"] == "p8"]
    sections = []
    if f["shelters"]:
        blocks: list[dict[str, Any]] = []
        if risk:
            blocks.append(_action(1, "위험구역 마을 대피소", ["shelters"], ["p.79"]))
            blocks.append(
                {
                    "type": "list",
                    "style": "bullet",
                    "writer": "조립기",
                    "rows": [_row(r) for r in risk],
                }
            )
        if potential:
            blocks.append(_action(2, "잠재 위험구역 마을 대피소", ["shelters"], ["p.75"]))
            blocks.append(
                {
                    "type": "list",
                    "style": "bullet",
                    "writer": "조립기",
                    "rows": [_row(r) for r in potential],
                }
            )
        n, t = f["excluded_in_p8"], f["excluded_in_targets"]
        head = (
            f"※ 8시간 범위 안에 든 대피소 {n}곳은 후보에서 뺐습니다"
            "(안전한 후보가 없을 때만 예외 후보)."
            if n
            else "※ 8시간 범위 안에 든 대피소가 없어 제외한 곳은 없습니다."
        )
        if t:
            head += (
                f" 대피 대상 마을 안 대피소 {t}곳도 뺐습니다(대피하는 마을 안으로 대피시키지 않음)."
            )
        text = f"{head} 대피소의 실제 개방 여부와 남은 수용 인원은 확인이 필요합니다."
        blocks.append({"type": "note", "writer": "조립기", "text": text})
        sections.append({"title": "1. 대피소 지정", "blocks": blocks})
    if f["roads"]:
        sections.append(
            {
                "title": "2. 관련 통제",
                "blocks": [
                    _action(3, "큰 도로", ["roads"], ["p.79", "p.95"], see="E6"),
                ],
            }
        )
    anchors = [
        a for s in sections for b in s["blocks"] if b["type"] == "action" for a in b["anchors"]
    ]
    return {
        "sections": sections,
        "do_not_state": [w["field"] for w in e4["withheld"]] + ["대피 경로"],
        "anchor_basis": list(dict.fromkeys(ANCHOR_IDS[a] for a in anchors)),
    }
