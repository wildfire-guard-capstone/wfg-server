import json
import re
from typing import Any

DATA_BLOCKS = ("list", "table", "note")


def data_blocks(item: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {k: v for k, v in b.items() if k != "writer"}
        for s in item.get("sections", [])
        for b in s.get("blocks", [])
        if b.get("type") in DATA_BLOCKS
    ]


def _plain(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"\1", text or "")


def block_lines(block: dict[str, Any]) -> list[str]:
    if block["type"] == "note":
        return [_plain(block.get("text", ""))]
    if block["type"] == "list":
        return [f"- {_plain(r.get('text', ''))}" for r in block.get("rows", [])]
    if block["type"] == "table":
        head = block.get("head") or []
        keys = None
        out = [" | ".join(head)] if head else []
        for r in block.get("rows", []):
            if isinstance(r, dict):
                keys = keys or [k for k in r if k not in ("id",)]
                out.append(" | ".join(_plain(str(r.get(k, ""))) for k in keys))
            else:
                out.append(" | ".join(_plain(str(x)) for x in r))
        return out
    return []


def topics_of(item: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for s in item.get("sections", []):
        for b in s.get("blocks", []):
            if b.get("type") == "action":
                out.append(
                    {
                        "action": b["id"],
                        "section": s.get("title", ""),
                        "topic": b.get("topic", ""),
                        "use": b.get("use", []) or [],
                        "see": b.get("see"),
                    }
                )
    return out


def judgment_of(item: dict[str, Any]) -> dict[str, Any]:
    tables = [block_lines(b) for b in data_blocks(item)]
    return {
        "id": item["id"],
        "name": item.get("name", ""),
        "finding": item.get("finding", ""),
        "facts": item.get("facts", {}),
        "withheld": [
            f"{w.get('field')}({w.get('reason')})" for w in item.get("withheld", []) or []
        ],
        "do_not_state": item.get("do_not_state", []) or [],
        "data": [ln for t in tables for ln in t if ln],
        "topics": [
            {"topic": tp["topic"], "section": tp["section"], "use": tp["use"]}
            for tp in topics_of(item)
        ],
    }


KIND_KEYS: dict[str, list[tuple[str, str]]] = {
    "S2": [
        ("life.villages", "마을"),
        ("life.vulnerable", "취약시설"),
        ("houses.in_p5", "주택"),
        ("power", "송전선"),
        ("substations", "변전소"),
        ("temple", "사찰"),
        ("heritage.items", "국가유산"),
    ],
    "E1": [("zones.burning", "위험구역"), ("zones.p5", "위험구역"), ("zones.p8", "잠재 위험구역")],
    "E2": [("immediate", "위험구역 마을"), ("pre_evac", "잠재 위험구역 마을")],
    "E3": [("immediate", "위험구역 취약시설"), ("pre_evac", "잠재 위험구역 취약시설")],
    "E4": [("shelters", "대피소"), ("roads", "큰 도로")],
    "E5": [("areas", "재난문자 지역")],
}


def _get(d: Any, path: str) -> Any:
    for k in path.split("."):
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def _full(v: Any) -> bool:
    if isinstance(v, dict):
        return any(_full(x) for x in v.values())
    return bool(v)


def _night(facts: Any) -> bool:
    if isinstance(facts, dict):
        if facts.get("now_is_night") is True:
            return True
        if facts.get("night") is True and not facts.get("passed"):
            return True
        return any(_night(v) for v in facts.values())
    if isinstance(facts, list):
        return any(_night(v) for v in facts)
    return False


def kinds(judgment: dict[str, Any]) -> list[str]:
    facts = judgment.get("facts") or {}
    out = [k for path, k in KIND_KEYS.get(judgment.get("id", ""), []) if _full(_get(facts, path))]
    if _night(facts):
        out.append("야간")
    return list(dict.fromkeys(out))


def text_of(judgment: dict[str, Any], common: dict[str, Any]) -> str:
    return json.dumps({"common": common, "judgment": judgment}, ensure_ascii=False)
