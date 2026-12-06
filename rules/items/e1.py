from typing import Any

from rules.items.names import label_of

ID, NAME = "E1", "위험구역 설정"
ZONES = ("burning", "p5", "p8")
EDGE_LABEL = "경계만 걸침(8시간 안 주택 없음)"


def village_targets(v: dict[str, Any], zones: tuple[str, ...] = ZONES) -> list[str]:
    rows = [r for z in zones for r in v[z]]
    ids = [f"village:{r['id']}" for r in rows]
    return ids + [f"admin_village:{a['id']}" for r in rows for a in r.get("admin_villages") or []]


def _names(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"name": label_of(r), "emd": r["emd"]} for r in rows]


def _edges(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"name": r["name"], "emd": r["emd"], "houses": r["houses"]} for r in rows]


def by_emd(rows: list[dict[str, Any]], sep: str = " · ") -> str:
    groups: dict[str, list[str]] = {}
    for r in rows:
        groups.setdefault(r["emd"], []).append(label_of(r))
    return ", ".join(f"{emd} {sep.join(names)}" for emd, names in groups.items())


def e1_input(bundles: dict[str, Any]) -> dict[str, Any] | None:
    v = bundles["villages"]
    if not any(v[z] for z in ZONES):
        return None
    facts = {"zones": {z: _names(v[z]) for z in ZONES}, "edge_only": _edges(v["edge"])}
    within = v["burning"] + v["p5"]
    status = "risk_zone" if within else "potential_only"
    parts = [("이미 닿음", v["burning"]), ("5시간 안", v["p5"])]
    listed = ", ".join(f"{label} {by_emd(rows)}" for label, rows in parts if rows)
    risk = (
        f"위험구역 {v['totals']['within_p5']['count']}곳: {listed}" if within else "위험구역 없음"
    )
    potential = (
        f" / 잠재 위험구역 {v['totals']['p8']['count']}곳: {by_emd(v['p8'])}" if v["p8"] else ""
    )
    edge = f" / {EDGE_LABEL} {len(v['edge'])}곳: {by_emd(v['edge'])}" if v["edge"] else ""
    return {
        "id": ID,
        "name": NAME,
        "status": status,
        "finding": risk + potential + edge,
        "facts": facts,
        "targets": village_targets(v),
        "withheld": [],
        "rule_basis": ["SM-p075"],
    }
