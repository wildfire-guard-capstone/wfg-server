from typing import Any

from rules.items.e1 import village_targets
from rules.items.jurisdiction import jurisdiction, jurisdiction_unknown
from rules.items.names import approach, label_of

ID, NAME = "S2", "진화 우선지역·보호대상·시설 보호"
COUNT_BASIS = "주용도 확인 건물 기준, 최소값"
UNKNOWN_FIXED = [{"field": "필요한 소방차 수와 배치 위치", "reason": "산정 기준 없음"}]


def _life_village(r: dict[str, Any]) -> dict[str, Any]:
    f = r["field"]
    return {
        "name": label_of(r),
        "ri": r["name"],
        "emd": r["emd"],
        "zone": r["zone"],
        "from": r["from"],
        "by": r["until"],
        **approach(r),
        "evac_order": f["evac_order"],
        "evacuated": f["evacuated"],
        "people": r["population"],
        "alert_sent_at": f["alert_at"],
    }


def _life_facility(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": r["name"],
        "kind": r["kind"],
        "village": r["village"],
        "zone": r["zone"],
        "by": r["until"],
        "daytime_only": r["daytime_only"],
    }


def _place(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": r["name"],
        "kind": r["kind"],
        "emd": r["emd"],
        "village": r["village"],
        "zone": r["zone"],
        "from": r["from"],
        "arrival": r["until"],
    }


def _power(r: dict[str, Any], p8_until: str) -> dict[str, Any]:
    return {
        "name": r["name"],
        "voltage_kv": r["voltage_kv"],
        "zone": r["zone"],
        "from": r["from"],
        "arrival": r["until"],
        "km_p5": r["km_p5"],
        "km_p8": r["km_p8"],
        "p8_until": p8_until,
        "p8_adds": r["p8_adds"],
    }


def s2_input(bundles: dict[str, Any]) -> dict[str, Any]:
    v, vul, h, pr = (
        bundles["villages"],
        bundles["vulnerable"],
        bundles["houses"],
        bundles["protected"],
    )
    p8_until = bundles["time"]["until"][8]
    facts = {
        "life": {
            "villages": [_life_village(r) for r in v["burning"] + v["p5"]],
            "vulnerable": [_life_facility(r) for r in vul["in_range"] if r["zone"] != "p8"],
        },
        "houses": {
            "in_p5": [
                {"village": r["village"], "houses": r["houses"]}
                for r in h["within_p5"]["by_village"]
            ],
            "in_p5_total": h["within_p5"]["total"],
            "count_basis": COUNT_BASIS if h["is_minimum"] else "",
        },
        "power": [_power(r, p8_until) for r in pr["power_lines"]],
        "substations": [_place(r) for r in pr["substations"]],
        "temple": [_place(r) for r in pr["temples"]],
        "heritage": {
            "total": pr["heritage"]["total"],
            "in_p8": pr["heritage"]["in_p8"],
            "items": [_place(r) for r in pr["heritage"]["items"]],
        },
        "jurisdiction": jurisdiction(bundles),
    }
    status = []
    if facts["life"]["villages"]:
        status.append("life")
    if facts["power"] or facts["substations"] or facts["temple"] or facts["heritage"]["items"]:
        status.append("infrastructure")
    if facts["houses"]["in_p5_total"]:
        status.append("property")
    return {
        "id": ID,
        "name": NAME,
        "status": status or ["forest_only"],
        "finding": _finding(facts, v, vul),
        "facts": facts,
        "targets": _targets(v, vul, pr),
        "withheld": pr["unknown"]
        + [dict(u) for u in UNKNOWN_FIXED]
        + jurisdiction_unknown(bundles),
        "rule_basis": pr["basis"],
    }


def _targets(v: dict[str, Any], vul: dict[str, Any], pr: dict[str, Any]) -> list[str]:
    ids = village_targets(v, ("burning", "p5"))
    ids += [f"facility:{r['id']}" for r in vul["in_range"] if r["zone"] != "p8"]
    ids += [f"map_feature:power_line:{r['id']}" for r in pr["power_lines"]]
    ids += [
        f"facility:{r['id']}" for r in pr["substations"] + pr["temples"] + pr["heritage"]["items"]
    ]
    return ids


def _finding(facts: dict[str, Any], v: dict[str, Any], vul: dict[str, Any]) -> str:
    parts = []
    if facts["life"]["villages"]:
        n_v, n_f = v["totals"]["within_p5"]["count"], vul["counts"]["within_p5"]
        parts.append(f"① 인명: 마을 {n_v}곳" + (f" · 취약시설 {n_f}곳" if n_f else ""))
    infra = [f"{p['name']} {p['km_p5'] or p['km_p8']} km" for p in facts["power"]]
    infra += [f"{s['name']}({s['kind']})" for s in facts["substations"] + facts["temple"]]
    infra += [f"{s['name']}({s['kind']})" for s in facts["heritage"]["items"]]
    if infra:
        parts.append("② " + " · ".join(infra))
    if facts["houses"]["in_p5"]:
        houses = ", ".join(f"{r['village']} 최소 {r['houses']}동" for r in facts["houses"]["in_p5"])
        parts.append(f"③ 주택 {houses}")
    return " ".join(parts) if parts else "5시간 안 보호대상 없음"
