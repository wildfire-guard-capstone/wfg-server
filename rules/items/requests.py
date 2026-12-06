from typing import Any

from rules.items.names import approaching, label_of

HEAD = ["관련 기관", "세부 대상(기관명)", "대상", "시각", "항목"]
ROW_KEYS = ("group", "agency", "target", "when", "item")
HELI_GROUP = {"산림청 헬기": "산림 헬기", "소방 헬기": "소방 헬기", "지자체 임차헬기": "임차 헬기"}
CENTRAL_ROOM = "중앙재난안전상황실"


def _row(group: str, agency: str, target: str, when: str, item: str) -> dict[str, str]:
    return {"group": group, "agency": agency, "target": target, "when": when, "item": item}


def _home(b: dict[str, Any]) -> dict[str, Any]:
    ag = b["agencies"]
    return next((r for r in ag["by_sigungu"] if r["sigungu"] == ag["home"]), {})


def _when(r: dict[str, Any]) -> str:
    if r["zone"] == "burning":
        return "지금"
    if approaching(r):
        return f"{r['until']}에 불이 {r['approach_km']} km까지 접근"
    return f"{r['from']} ~ {r['until']}"


def _join(names) -> str:
    return ", ".join(dict.fromkeys(n for n in names if n))


def _spare(r: dict[str, Any]) -> int | None:
    return r["available"]["helicopters" if r["kind"].endswith("헬기") else "vehicles"]


def s_rows(b: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    pr, h, home = b["protected"], b["houses"], _home(b)
    heritage = [r for r in pr["temples"] + pr["heritage"]["items"] if r["zone"] != "p8"]
    houses = [f"{r['village']} 주택 최소 {r['houses']}동" for r in h["within_p5"]["by_village"]]
    if houses or heritage:
        target = ", ".join(houses + [r["name"] for r in heritage])
        rows.append(_row("소방", home.get("fire") or "관할 소방서", target, "5시간 안", "S2"))
    for line in pr["power_lines"]:
        if line["km_p5"]:
            target = f"{line['name']}({line['km_p5']} km)"
            rows.append(_row("전력", "한국전력공사", target, "5시간 안", "S2"))
    if heritage:
        names = _join(r["name"] for r in heritage)
        police = _join((r["police"] or {}).get("name") for r in heritage) or "관할 경찰서"
        rows.append(_row("경찰", police, names, "5시간 안", "S2"))
        rows.append(_row("국가유산", "국가유산청", names, "5시간 안", "S2"))
    mob = b["mobilization"]
    air = mob["now"]["air"]
    reach = "전국" if air["kind"] == "national" else f"발화지 반경 {air['km']} km 안"
    support = [
        r
        for r in mob["bases"]
        if r["first_scope"] == "now" and r["jurisdiction"] == "응원" and _spare(r) != 0
    ]
    targets = {"산림청 헬기": f"진화헬기({reach})", "소방 헬기": "소방헬기"}
    targets["지자체 임차헬기"] = "임차헬기"
    for kind, group in HELI_GROUP.items():
        bases = [r for r in support if r["kind"] == kind]
        if bases:
            agency = _join(r["sigungu"] if kind == "지자체 임차헬기" else r["name"] for r in bases)
            rows.append(_row(group, agency, targets[kind], "지금", "S3"))
    ground = [r for r in support if r["kind"].startswith("지상")]
    if ground:
        share = mob["now"]["ground"]["extra"]["share"] or "100%"
        rows.append(
            _row(
                "지상 응원",
                _join(r["name"] for r in ground),
                f"진화인력 · 장비({share})",
                "지금",
                "S3",
            )
        )
    return rows


def e_rows(b: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    vul, home = b["vulnerable"]["in_range"], _home(b)
    if vul:
        now = [r for r in vul if r["zone"] != "p8"]
        medical = b["agencies"]["emergency_medical"]
        if now and medical:
            groups: dict[str, list[str]] = {}
            for r in now:
                groups.setdefault(_when(r), []).append(r["name"])
            rows.append(
                _row(
                    "의료",
                    _join(m["name"] for m in medical),
                    "; ".join(", ".join(names) for names in groups.values()),
                    "; ".join(groups),
                    "E3",
                )
            )
    for r in b["roads"]["sections"]:
        agency = _join([(r["police"] or {}).get("name") or "관할 경찰서", "한국도로공사"])
        rows.append(_row("교통", agency, f"{r['road']} {r['section']}", _when(r), "E4"))
    n = b["villages"]["totals"]["within_p5"]["count"]
    if n:
        rows.append(
            _row(
                "치안",
                home.get("police") or "관할 경찰서",
                f"위험구역 {n}개 리",
                "",
                "E2",
            )
        )
    areas = b["alerts"]["areas"]
    if areas:
        sido = b["agencies"]["sido"]
        stages = []
        for level, label in (("go", "Go"), ("set", "Set")):
            emds = [a["emd"] for a in areas if a["level"] == level]
            if emds:
                stages.append(f"{label}: {'·'.join(emds)}")
        rows.append(
            _row(
                "재난방송",
                f"{CENTRAL_ROOM} 또는 {sido} 재난안전상황실",
                ", ".join(stages),
                "",
                "E5",
            )
        )
        v = b["villages"]
        by_emd: dict[str, list[str]] = {}
        for r in v["burning"] + v["p5"] + v["p8"]:
            by_emd.setdefault(r["emd"], []).append(label_of(r))
        heads = ", ".join(f"{emd} {' · '.join(names)}" for emd, names in by_emd.items())
        emds = "·".join(dict.fromkeys(a["emd"] for a in areas))
        rows.append(
            _row("마을 조직", f"{heads or emds} 이장, 마을순찰대", f"{emds} 주민", "", "E2")
        )
    return rows
