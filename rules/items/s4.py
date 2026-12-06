from typing import Any

ID, NAME = "S4", "진화 방식·시간대 전략"


def s4_input(bundles: dict[str, Any]) -> dict[str, Any]:
    sun, w = bundles["time"]["sun"], bundles["weather"]
    hours = w["max"]["hours"]
    label = hours[0] if len(hours) == 1 else f"{hours[0]}~{hours[-1]}"
    facts = {
        "sun": {
            "sunset": sun["sunset"]["at"],
            "sunset_zone": sun["sunset"]["zone"],
            "sunrise": sun["sunrise"]["at"],
            "now_is_night": sun["now_is_night"],
        },
        "now": {
            "wind_dir": w["now"]["dir"],
            "wind_ms": w["now"]["ms"],
            "temp_c": w["now"]["temp_c"],
            "rh_pct": w["now"]["rh_pct"],
        },
        "wind": [{"at": r["at"], "dir": r["dir"], "ms": r["ms"]} for r in w["hourly"]],
        "max": {"ms": w["max"]["ms"], "dir": w["max"]["dir"], "label": label},
    }
    status = "night" if sun["now_is_night"] else "day"
    when = "지금 밤" if status == "night" else "지금 낮"
    finding = (
        f"{when} · 일몰 {facts['sun']['sunset']} · 일출 {facts['sun']['sunrise']}"
        f" · 최대 풍속 {facts['max']['ms']} m/s({facts['max']['dir']}, {label})"
    )
    return {
        "id": ID,
        "name": NAME,
        "status": status,
        "finding": finding,
        "facts": facts,
        "targets": [],
        "withheld": w["unknown"],
        "rule_basis": ["SM-p077", "SM-p078"],
    }
