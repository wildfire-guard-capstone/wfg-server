from typing import Any

from rules.items.e1 import village_targets
from rules.items.jurisdiction import jurisdiction, jurisdiction_unknown
from rules.items.names import approach, approaching, label_of

ID, NAME = "E2", "대피 대상·순서·시점"


def _row(r: dict[str, Any]) -> dict[str, Any]:
    f = r["field"]
    return {
        "name": label_of(r),
        "emd": r["emd"],
        "zone": r["zone"],
        "people": r["population"],
        "elderly": r["pop65_est"],
        "from": r["from"],
        "until": r["until"],
        "night": r["night"],
        "passed": r["passed"],
        **approach(r),
        "evac_order": f["evac_order"],
        "evacuated": f["evacuated"],
        "pre_evac_done": f["pre_evac_done"],
        "alert_sent_at": f["alert_at"],
        "reported_at": f["reported_at"],
    }


def e2_input(bundles: dict[str, Any]) -> dict[str, Any] | None:
    v, sun = bundles["villages"], bundles["time"]["sun"]
    immediate = [_row(r) for r in v["burning"] + v["p5"]]
    pre_evac = [_row(r) for r in v["p8"]]
    if not immediate and not pre_evac:
        return None
    facts = {
        "immediate": immediate,
        "pre_evac": pre_evac,
        "immediate_total": v["totals"]["within_p5"]["population"],
        "sunset": sun["sunset"]["at"],
        "now_is_night": sun["now_is_night"],
        "jurisdiction": jurisdiction(bundles),
    }
    if any(not r["evac_order"] for r in immediate):
        status = "order_needed"
    elif any(not r["pre_evac_done"] for r in pre_evac):
        status = "pre_evac_needed"
    else:
        status = "all_reported"
    return {
        "id": ID,
        "name": NAME,
        "status": status,
        "finding": _finding(v, pre_evac, sun),
        "facts": facts,
        "targets": village_targets(v),
        "withheld": v["unknown"] + jurisdiction_unknown(bundles),
        "rule_basis": ["SM-p075", "SM-p076", "SM-p079"],
    }


def _finding(v: dict[str, Any], pre_evac: list[dict[str, Any]], sun: dict[str, Any]) -> str:
    t = v["totals"]
    parts = []
    if t["within_p5"]["count"]:
        parts.append(f"위험구역 {t['within_p5']['count']}곳 {t['within_p5']['population']:,}명")
    if pre_evac:
        names = ", ".join(r["name"] + _night_mark(r) for r in pre_evac)
        parts.append(f"잠재 위험구역 {t['p8']['count']}곳 {t['p8']['population']:,}명: {names}")
    tail = f" · 일몰 {sun['sunset']['at']}" if any(r["night"] for r in pre_evac) else ""
    return " / ".join(parts) + tail


def _night_mark(r: dict[str, Any]) -> str:
    if not r["night"]:
        return ""
    return " 밤에 가까워짐" if approaching(r) else " 밤에 닿음"
