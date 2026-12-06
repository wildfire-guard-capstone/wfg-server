from typing import Any

from rules.items.names import village_label

ID, NAME = "S5", "진화인력 안전·투입 관리"
RULE_BASIS = ["SM-p077", "REG-ROLE-a8", "REG-ROLE-a9-h01-03", "REG-ROLE-a9-h04"]
RULE_BASIS += [f"REG-ROLE-t{t}-p{p}" for t in (2, 3) for p in range(1, 5)]


def s5_input(bundles: dict[str, Any]) -> dict[str, Any] | None:
    crew, sp, w = bundles["resources"]["crew"], bundles["spread"], bundles["weather"]
    if crew["total"] == 0:
        return None
    hours = w["max"]["hours"]
    label = hours[0] if len(hours) == 1 else f"{hours[0]}~{hours[-1]}"
    facts = {
        "crew_total": crew["total"],
        "crew_by": crew["by"],
        "leaders": crew["orgs"],
        "org_count": crew["org_count"],
        "front": {
            "dir": sp["dir"],
            "villages": [
                village_label(r["name"], r["admin_villages"]) for r in sp["next_villages"]
            ],
        },
        "wind": {"label": label, "dir": w["max"]["dir"], "ms": w["max"]["ms"]},
    }
    crew_text = "상황 보고 전" if crew["total"] is None else f"{crew['total']}명"
    front = facts["front"]
    ahead = f", 다음 마을 {' · '.join(front['villages'])}" if front["villages"] else ""
    finding = (
        f"투입 인력 {crew_text} · 주 확산 방향 {front['dir'] or '모름'}{ahead}"
        f" · 최대 풍속 {w['max']['ms']} m/s({w['max']['dir']}, {label})"
    )
    withheld = [u for u in bundles["resources"]["unknown"] if u["field"] != "인력 보유 · 대기 수"]
    withheld += [u for u in w["unknown"] if u["field"] == "풍향 급변"] + sp["unknown"]
    return {
        "id": ID,
        "name": NAME,
        "status": "crew_deployed",
        "finding": finding,
        "facts": facts,
        "targets": [],
        "withheld": withheld,
        "rule_basis": list(RULE_BASIS),
    }
