from typing import Any

ID, NAME = "S3", "진화자원 현황·동원 범위"
STATUS = {"up": "scope_expands", "same": "same_scope", "down": "same_scope"}


def _base(r: dict[str, Any]) -> dict[str, Any]:
    keys = ("name", "kind", "sigungu", "jurisdiction", "km", "available", "deployed")
    return {k: r[k] for k in keys}


def _scope_text(s: dict[str, Any]) -> str:
    g = s["ground"]
    ground = f"{g['home']['name']} {g['home']['share']}"
    extra = g["extra"]
    if extra["kind"] == "neighbors":
        ground += f" + 인접 시군 {extra['share']}"
    elif extra["kind"] == "sido":
        ground = f"{extra['names'][0]} {extra['share']}"
    air = "전국" if s["air"]["kind"] == "national" else f"발화지 반경 {s['air']['km']} km"
    return f"지상 {ground} · 공중 {air}"


def s3_input(bundles: dict[str, Any]) -> dict[str, Any]:
    res, mob = bundles["resources"], bundles["mobilization"]
    facts = {
        "deployed": {k: res[k] for k in ("helicopter", "crew", "vehicle", "by_base")},
        "scope": {"now": mob["now"], "p5": mob["p5"]},
        "available_now": [_base(r) for r in mob["bases"] if r["first_scope"] == "now"],
        "added_at_p5": [_base(r) for r in mob["bases"] if r["first_scope"] == "p5"],
    }
    status = STATUS[bundles["stage"]["trend"]]
    return {
        "id": ID,
        "name": NAME,
        "status": status,
        "finding": _finding(facts, status),
        "facts": facts,
        "targets": [],
        "withheld": res["unknown"] + mob["unknown"],
        "rule_basis": mob["basis"],
    }


def _finding(f: dict[str, Any], status: str) -> str:
    d = f["deployed"]
    if d["crew"]["total"] is None:
        head = "투입: 상황 보고 전"
    else:
        head = (
            f"투입: 헬기 {d['helicopter']['total']} · 장비 {d['vehicle']['total']}"
            f" · 인력 {d['crew']['total']}"
        )
    now, p5 = f["scope"]["now"], f["scope"]["p5"]
    if status == "scope_expands":
        tail = f"현재 {now['stage']} → 5시간 뒤 {p5['stage']}: 동원 범위 {_scope_text(p5)}으로 확대"
    else:
        tail = f"현재 {now['stage']} 동원 범위: {_scope_text(now)}"
    return f"{head} / {tail}"
