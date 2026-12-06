from collections.abc import Sequence
from typing import Any


def village_label(name: str, admin: Sequence[str] | None = None) -> str:
    return f"{name}({', '.join(admin)})" if admin else name


def label_of(row: dict[str, Any]) -> str:
    return village_label(row["name"], [a["name"] for a in row.get("admin_villages") or []])


def approach(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row[k] for k in ("touched", "approach_km") if k in row}


def approaching(row: dict[str, Any]) -> bool:
    return row.get("touched") is False


def when(row: dict[str, Any]) -> str:
    if row["zone"] == "burning":
        return "지금(이미 닿음)"
    night = "(밤)" if row["night"] else ""
    if approaching(row):
        return f"{row['until']}에 불이 {row['approach_km']} km까지 접근{night}"
    return f"{row['from']} ~ {row['until']} 닿을 수 있음{night}"
