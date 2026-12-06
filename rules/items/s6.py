from typing import Any

from rules.items.requests import s_rows

ID, NAME = "S6", "유관기관 동원·협조 요청"


def s6_input(bundles: dict[str, Any]) -> dict[str, Any] | None:
    rows = s_rows(bundles)
    if not rows:
        return None
    return {
        "id": ID,
        "name": NAME,
        "status": "coordination_needed",
        "finding": f"다른 기관에 요청할 일 {len(rows)}건 · 단계 발령 협의(산림청장)는 S1",
        "facts": {"request_count": len(rows)},
        "rows": rows,
        "targets": [],
        "withheld": bundles["agencies"]["unknown"],
        "rule_basis": ["SM-p022", "SM-p073"],
    }
