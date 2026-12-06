from typing import Any

from rules.items.requests import e_rows

ID, NAME = "E6", "유관기관 요청"


def e6_input(bundles: dict[str, Any]) -> dict[str, Any] | None:
    rows = e_rows(bundles)
    if not rows:
        return None
    return {
        "id": ID,
        "name": NAME,
        "status": "coordination_needed",
        "finding": f"다른 기관에 요청할 일 {len(rows)}건",
        "facts": {"request_count": len(rows)},
        "rows": rows,
        "targets": [],
        "withheld": [],
        "rule_basis": [],
    }
