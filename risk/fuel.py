import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np

LB_FT2_PER_T_HA = 0.020482
CM_PER_FT = 30.48
CONIFER = {"소나무", "잣나무", "리기다소나무", "곰솔", "기타침엽수"}
BROADLEAF = {"상수리나무", "굴참나무", "신갈나무", "기타활엽수"}
STANDARD_TYPE = {101: "초지", 102: "초지", 122: "관목림"}
NON_BURNABLE = {91, 92, 93, 98, 99}


@dataclass(frozen=True)
class FuelModel:
    code: int
    type: str
    load_t_ha: float
    depth_cm: float
    age_years: float
    species: str = ""


def _csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _forest_type(species: str) -> str:
    if species in CONIFER:
        return "침엽수림"
    if species in BROADLEAF:
        return "활엽수림"
    if species == "혼효림":
        return "혼효림"
    raise ValueError(f"모르는 수종: {species}")


def load_fuel_models(deck: Path, tables: Path | None = None) -> dict[int, FuelModel]:
    deck = Path(deck)
    tables = Path(tables) if tables else deck
    lib = {}
    for row in csv.reader(open(deck / "inputs" / "fuel_models.csv", encoding="utf-8-sig")):
        if row and row[0].strip().isdigit():
            code = int(row[0])
            loads = [float(x) for x in row[3:8]]
            lib[code] = (sum(loads) / LB_FT2_PER_T_HA, float(row[11]) * CM_PER_FT)
    raw = {
        (r["수종"], float(r["영급"]), float(r["경급"])): r
        for r in _csv(tables / "scripts" / "fuel_table_raw.csv")
    }
    out: dict[int, FuelModel] = {}
    for r in _csv(tables / "inputs" / "fuel_model_mapping.csv"):
        code = int(r["fbfm"])
        sp, age, dia = r["수종"], float(r["영급"]), float(r["경급"])
        src = raw[(sp, age, dia)]
        surface = sum(float(r[k]) for k in ("h1", "h10", "h100", "낙엽층"))
        load = float(src["연소가능수관연료량"]) + surface + float(src["유기물층"])
        out[code] = FuelModel(
            code, _forest_type(sp), round(load, 3), round(lib[code][1], 2), 10 * age - 5, sp
        )
    for code, t in STANDARD_TYPE.items():
        if code in lib:
            out[code] = FuelModel(code, t, round(lib[code][0], 3), round(lib[code][1], 2), 0.0)
    for code in NON_BURNABLE:
        out[code] = FuelModel(code, "비연소", 0.0, 0.0, 0.0)
    return out


TYPE_ID = {"비연소": 0, "활엽수림": 1, "혼효림": 2, "관목림": 3, "침엽수림": 4, "초지": 5}
TYPE_NAME = {v: k for k, v in TYPE_ID.items()}


def fuel_layers(fbfm: np.ndarray, models: dict[int, FuelModel]) -> dict[str, np.ndarray]:
    codes = np.unique(fbfm)
    keys = ("fuel_type", "fuel_load", "fuel_depth", "stand_age")
    out = {k: np.full(fbfm.shape, np.nan) for k in keys}
    for c in codes.tolist():
        m = models.get(int(c))
        if m is None:
            continue
        sel = fbfm == c
        out["fuel_type"][sel] = TYPE_ID[m.type]
        out["fuel_load"][sel] = m.load_t_ha
        out["fuel_depth"][sel] = m.depth_cm
        out["stand_age"][sel] = m.age_years
    return out


def fuel_type_grade(type_id: np.ndarray) -> np.ndarray:
    from risk.criteria import FUEL_TYPE_GRADE

    out = np.full(type_id.shape, np.nan)
    for tid, name in TYPE_NAME.items():
        out[type_id == tid] = FUEL_TYPE_GRADE[name]
    return out


def canopy_height_grade(height_m: np.ndarray, cover_pct: np.ndarray) -> np.ndarray:
    from risk.criteria import grade

    g = grade("canopy_height", height_m)
    none = (np.nan_to_num(cover_pct) <= 0) | (np.nan_to_num(height_m) <= 0)
    g[none & ~np.isnan(height_m)] = 1.0
    return g
