import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEPLOYED_LABELS: dict[str, dict[str, str]] = {
    "helicopter": {
        "forest": "산림청",
        "local": "지자체",
        "fire": "소방",
        "military": "군",
        "police": "경찰",
        "unknown": "미상",
    },
    "crew": {
        "special_crew": "진화대",
        "forest_officials": "공무원",
        "fire": "소방",
        "military": "군",
        "police": "경찰",
        "other": "기타",
    },
    "vehicle": {"forest_vehicle": "지휘·진화차", "fire_truck": "소방차", "other": "기타"},
}
UNSPECIFIED = {"helicopter": "unknown", "crew": "other", "vehicle": "other"}


def slot_value(g: dict[str, Any], group: str, key: str) -> int:
    known = sum(int(v) for k, v in g.items() if k != "total")
    total = int(g.get("total", known))
    if key == "total":
        return total
    value = int(g.get(key, 0))
    return value + max(0, total - known) if key == UNSPECIFIED.get(group) else value


GROUP_NAMES = {"helicopter": "헬기", "vehicle": "차량", "crew": "인력"}
GROUP_UNITS = {"helicopter": "대", "vehicle": "대", "crew": "명"}
ITEM_NAMES = {
    "S1": "대응단계 판단·격상 검토·지휘권 인계",
    "S2": "진화 우선지역·보호대상·시설 보호",
    "S3": "진화자원 현황·동원 범위",
    "S4": "진화 방식·시간대 전략",
    "S5": "진화인력 안전·투입 관리",
    "S6": "유관기관 동원·협조 요청",
    "E1": "위험구역 설정",
    "E2": "대피 대상·순서·시점",
    "E3": "취약시설 조치",
    "E4": "대피소 지정 및 관련 통제",
    "E5": "재난문자·방송 전파",
    "E6": "유관기관 요청",
}


@dataclass
class Context:
    incident: dict[str, Any]
    reader: str
    situation: dict[str, Any] = field(default_factory=dict)
    proposal: dict[str, Any] | None = None
    bundles: dict[str, Any] = field(default_factory=dict)
    items: list[dict[str, Any]] = field(default_factory=list)
    previous: dict[str, Any] | None = None
    corrections: list[dict[str, Any]] = field(default_factory=list)
    villages: list[dict[str, Any]] = field(default_factory=list)
    capacity: dict[str, int] = field(default_factory=dict)
    revision: str = "rev-0"

    @property
    def ended(self) -> bool:
        return self.incident.get("status") in ("종료", "ENDED")

    @property
    def has_proposal(self) -> bool:
        return self.proposal is not None and bool(self.bundles)

    def item(self, code: str) -> dict[str, Any] | None:
        code = (code or "").upper()
        return next((i for i in self.items if i.get("item_code") == code), None)

    def item_codes(self) -> list[str]:
        return [i["item_code"] for i in self.items]

    def chunk(self, chunk_id: str) -> dict[str, Any] | None:
        for item in self.items:
            for c in item.get("evidence") or []:
                if c.get("chunk_id") == chunk_id:
                    return c
        return None

    def zone_villages(self) -> list[dict[str, Any]]:
        v = self.bundles.get("villages") or {}
        return [x for zone in ("burning", "p5", "p8") for x in v.get(zone) or []]

    def village_field(self, village_id: Any) -> dict[str, Any]:
        live = (self.situation.get("villages") or {}).get(str(village_id))
        if live is not None:
            return live
        for v in self.zone_villages():
            if str(v.get("id")) == str(village_id):
                return v.get("field") or {}
        return {}


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def paragraphs(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [b for s in sections for b in s.get("blocks", []) if b.get("type") == "paragraph"]


def item_row(written: dict[str, Any], engine_item: dict[str, Any]) -> dict[str, Any]:
    paras = paragraphs(written.get("sections") or [])
    order = ["즉시", "대기", "협의", "요청"]
    cats = {p.get("category") for p in paras}
    return {
        "item_code": written["id"],
        "name": written.get("name") or engine_item.get("name") or ITEM_NAMES.get(written["id"]),
        "state": written.get("state", "ok"),
        "categories": [c for c in order if c in cats],
        "sections": written.get("sections") or [],
        "evidence": written.get("evidence") or [],
        "text": "\n".join(p.get("body", "") for p in paras),
        "detail": engine_item,
    }


def situation_from_bundles(bundles: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"villages": {}}
    for v in (bundles.get("villages") or {}).get("burning", []) + (
        (bundles.get("villages") or {}).get("p5", [])
        + (bundles.get("villages") or {}).get("p8", [])
    ):
        f = {k: val for k, val in (v.get("field") or {}).items() if val not in (None, False)}
        if f:
            out["villages"][str(v["id"])] = f
    res = bundles.get("resources") or {}
    deployed: dict[str, Any] = {}
    for group, labels in DEPLOYED_LABELS.items():
        g = res.get(group)
        if not g:
            continue
        back = {lab: key for key, lab in labels.items()}
        values = {back[b["label"]]: b["n"] for b in g.get("by", []) if b.get("label") in back}
        deployed[group] = {"total": g.get("total", sum(values.values())), **values}
    if deployed:
        out["deployed"] = deployed
    return out


def from_round(round_dir: str | Path, villages: list[dict[str, Any]] | None = None) -> Context:
    d = Path(round_dir)
    llm_input = _load(d / "02_rules" / "llm_input.json")
    written = _load(d / "05_output" / "proposal.json")
    written = written["items"] if isinstance(written, dict) else written
    engine = {it["id"]: it for it in llm_input["items"]}
    bundles, common = llm_input["bundles"], llm_input["common"]
    prop = common.get("proposal", {})
    items = [item_row(w, engine.get(w["id"], {})) for w in written]
    zone = [
        {"id": v["id"], "name": v["name"], "emd": v.get("emd"), "sigungu": v.get("sigungu")}
        for z in ("burning", "p5", "p8")
        for v in (bundles.get("villages") or {}).get(z, [])
    ]
    seen = {str(v["id"]) for v in zone}
    directory = zone + [v for v in villages or [] if str(v["id"]) not in seen]
    return Context(
        incident={
            "id": None,
            **common.get("incident", {}),
            "current_stage": common.get("current_stage"),
        },
        reader=common.get("reader", ""),
        situation=situation_from_bundles(bundles),
        proposal={
            "id": None,
            "version": prop.get("version"),
            "trigger": prop.get("trigger", "예측 갱신"),
            "created_at": prop.get("generated_at"),
            "base_at": prop.get("base_at"),
        },
        bundles=bundles,
        items=items,
        villages=directory,
    )
