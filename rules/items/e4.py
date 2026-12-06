from typing import Any

from rules.items.names import approach, village_label

ID, NAME = "E4", "대피소 지정 및 관련 통제"


def _village(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "village": village_label(r["village"], r["admin_villages"]),
        "emd": r["emd"],
        "zone": r["zone"],
        "from": r["from"],
        "until": r["until"],
        "night": r["night"],
        **approach(r),
        "people": r["population"],
        "elderly": r["pop65_est"],
        "origin": r["origin"],
        "village_sites": r["village_sites"],
        "hub_sites": r["hub_sites"],
        "excluded": r["excluded"],
        "no_options": r["no_options"],
    }


def _road(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "road": r["road"],
        "section": r["section"],
        "grade": r["grade"],
        "zone": r["zone"],
        "from": r["from"],
        "until": r["until"],
        "km": r["km"],
        "police": r["police"],
    }


def e4_input(bundles: dict[str, Any]) -> dict[str, Any] | None:
    sh, rd = bundles["shelters"], bundles["roads"]
    villages = [_village(r) for r in sh["villages"]]
    roads = [_road(r) for r in rd["sections"]]
    if not villages and not roads:
        return None
    status = []
    if villages:
        status.append("no_options" if sh["counts"]["no_options"] else "has_options")
    if roads:
        status.append("roads_at_risk")
    return {
        "id": ID,
        "name": NAME,
        "status": status,
        "finding": _finding(sh, roads),
        "facts": {
            "shelters": villages,
            "excluded_in_p8": sh["counts"]["in_p8"],
            "excluded_in_targets": sh["counts"]["in_targets"],
            "roads": roads,
        },
        "targets": [],
        "withheld": sh["unknown"] + rd["unknown"],
        "rule_basis": sh["basis"] + rd["basis"],
    }


def _finding(sh: dict[str, Any], roads: list[dict[str, Any]]) -> str:
    c = sh["counts"]
    parts = []
    if c["villages"]:
        head = (
            f"대피 대상 {c['villages']}개 리 중 {c['no_options']}개 리 대피소 후보 없음"
            if c["no_options"]
            else f"대피 대상 {c['villages']}개 리 모두 대피소 후보 있음"
        )
        targets = f" · 대피 대상 마을 안 대피소 {c['in_targets']}곳" if c["in_targets"] else ""
        parts.append(f"{head} · 8시간 범위 안 대피소 {c['in_p8']}곳{targets}")
    if roads:
        listed = " · ".join(f"{r['road']} {r['section']}({r['until']})" for r in roads)
        parts.append(f"5시간 안 큰 도로 구간: {listed}")
    return " / ".join(parts)
