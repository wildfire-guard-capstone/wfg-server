from typing import Any

from rules.items.jurisdiction import (
    hospitals,
    hospitals_unknown,
    jurisdiction,
    jurisdiction_unknown,
)
from rules.items.names import approach, village_label

ID, NAME = "E3", "취약시설 조치"


def _row(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": r["name"],
        "kind": r["kind"],
        "village": r["village"],
        "admin_village": r["admin_village"],
        "emd": r["emd"],
        "zone": r["zone"],
        "from": r["from"],
        "until": r["until"],
        "night": r["night"],
        "passed": r["passed"],
        **approach(r),
        "daytime_only": r["daytime_only"],
    }


def e3_input(bundles: dict[str, Any]) -> dict[str, Any] | None:
    v, t = bundles["vulnerable"], bundles["time"]
    rows = v["in_range"]
    if not rows:
        return None
    immediate = [_row(r) for r in rows if r["zone"] != "p8"]
    pre_evac = [_row(r) for r in rows if r["zone"] == "p8"]
    facts = {
        "immediate": immediate,
        "pre_evac": pre_evac,
        "daytime_only_count": v["counts"]["daytime_only"],
        "weekday": t["weekday"],
        "now_is_night": t["sun"]["now_is_night"],
        "jurisdiction": jurisdiction(bundles),
        "hospitals": hospitals(bundles),
    }
    return {
        "id": ID,
        "name": NAME,
        "status": "facilities_at_risk",
        "finding": _finding(immediate, pre_evac, v["counts"]),
        "facts": facts,
        "targets": [f"facility:{r['id']}" for r in rows],
        "withheld": v["unknown"] + jurisdiction_unknown(bundles) + hospitals_unknown(bundles),
        "rule_basis": v["basis"],
    }


def _list(rows: list[dict[str, Any]]) -> str:
    return " · ".join(f"{r['name']}({r['kind'] or '종류 모름'}, {place(r)})" for r in rows)


def place(r: dict[str, Any]) -> str:
    if not r["village"]:
        return "리 모름"
    return village_label(r["village"], [r["admin_village"]] if r["admin_village"] else None)


def _finding(
    immediate: list[dict[str, Any]], pre_evac: list[dict[str, Any]], counts: dict[str, int]
) -> str:
    parts = []
    if immediate:
        parts.append(f"위험구역 시설 {counts['within_p5']}곳: {_list(immediate)}")
    if pre_evac:
        parts.append(f"잠재 위험구역 시설 {counts['p8']}곳: {_list(pre_evac)}")
    return " / ".join(parts)
