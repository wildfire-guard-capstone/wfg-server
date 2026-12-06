from typing import Any

from rules.core.convert import num_text

ID, NAME = "S1", "대응단계 판단·격상 검토·지휘권 인계"

STATUS = {"up": "escalation_expected", "same": "maintain", "down": "maintain"}


def _decided_texts(point: dict[str, Any]) -> list[str]:
    minimum = "최소 " if point["facility_is_minimum"] else ""
    texts = {
        "area": f"피해면적 {num_text(point['area_ha'])} ha",
        "wind": f"평균풍속 {num_text(point['wind_ms'])} m/s",
        "facility": f"시설피해 우려 {minimum}{point['facility']}동",
    }
    return [texts[key] for key in point["decided_by"]]


def _point(point: dict[str, Any]) -> dict[str, Any]:
    return {**point, "decided_by": _decided_texts(point)}


def s1_input(bundles: dict[str, Any]) -> dict[str, Any]:
    stage, area, commander = bundles["stage"], bundles["area"], bundles["commander"]
    facts = {
        "now": _point(stage["now"]),
        "p5": _point(stage["p5"]),
        "change": stage["change"],
        "area": area,
        "commander": commander,
    }
    status = STATUS[stage["trend"]]
    return {
        "id": ID,
        "name": NAME,
        "status": status,
        "finding": _finding(status, facts),
        "facts": facts,
        "targets": [],
        "withheld": stage["unknown"] + commander["unknown"],
        "rule_basis": stage["basis"] + commander["basis"],
    }


def _basis(point: dict[str, Any]) -> str:
    if not point["decided_by"]:
        return f"피해면적 {num_text(point['area_ha'])} ha, 시설피해 우려 없음"
    return " · ".join(point["decided_by"])


def _finding(status: str, facts: dict[str, Any]) -> str:
    now, p5, change = facts["now"], facts["p5"], facts["change"]
    basis_now, basis_p5 = _basis(now), _basis(p5)
    prev = "" if change["prev"] is None else f", 직전 {change['prev']}"
    s_now, s_p5 = now["stage"], p5["stage"]
    if status == "escalation_expected":
        head = (
            f"현재 기준 {s_now}({basis_now}{prev}) · P5 기준 {s_p5}({basis_p5})"
            f" → 5시간 안에 {s_p5} 기준 도달 예상"
        )
    elif s_now == s_p5:
        head = f"현재 · P5 기준 모두 {s_now}({basis_now} → {basis_p5}{prev})"
    else:
        head = f"현재 기준 {s_now}({basis_now}{prev}) · P5 기준 {s_p5}({basis_p5})"
    cm = facts["commander"]
    chain = [cm["now"]["title"]] + [
        f"{s['title']}({s['from']} ~ {s['until']})" for s in cm["steps"]
    ]
    return f"{head} · 지휘권자 {' → '.join(chain)}"
