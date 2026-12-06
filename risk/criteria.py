from dataclasses import dataclass, replace

import numpy as np

Cond = tuple[str, float]

_OPS = {
    "<=": np.less_equal,
    "<": np.less,
    ">=": np.greater_equal,
    ">": np.greater,
}


@dataclass(frozen=True)
class Variable:
    key: str
    name: str
    axis: str
    weight: float
    unit: str
    rule: tuple[Cond, Cond, Cond, Cond] | None
    csv: str


CSV_VARIABLES: tuple[Variable, ...] = (
    Variable(
        "temp",
        "기온",
        "W",
        0.05,
        "℃",
        (("<=", 10), ("<=", 20), ("<=", 27), ("<=", 33)),
        "≤10 / 10.0001~20 / 20.0001~27 / 27.0001~33 / ≥33.0001",
    ),
    Variable(
        "precip",
        "강수량",
        "W",
        0.04,
        "mm",
        ((">", 10), (">", 5), (">", 1), (">", 0)),
        "≥10.0001 / 5.0001~10 / 1.0001~5 / 0.0001~1 / 0",
    ),
    Variable(
        "wind",
        "풍속",
        "W",
        0.10,
        "m/s",
        (("<=", 3), ("<=", 6), ("<=", 10), ("<=", 15)),
        "≤3 / 3.0001~6 / 6.0001~10 / 10.0001~15 / ≥15.0001",
    ),
    Variable(
        "humidity",
        "상대습도",
        "W",
        0.07,
        "%",
        ((">", 45), (">", 30), (">", 20), (">", 10)),
        "≥45.0001 / 30.0001~45 / 20.0001~30 / 10.0001~20 / ≤10",
    ),
    Variable(
        "pressure",
        "기압",
        "W",
        0.02,
        "hPa",
        ((">", 1020), (">", 1015), (">", 1005), (">", 1000)),
        "≥1,020.0001 / 1,015.0001~1,020 / 1,005.0001~1,015 / 1,000.0001~1,005 / ≤1,000",
    ),
    Variable(
        "ground_temp",
        "지면온도",
        "W",
        0.04,
        "℃",
        (("<=", 15), ("<=", 25), ("<=", 35), ("<=", 45)),
        "≤15 / 15.0001~25 / 25.0001~35 / 35.0001~45 / ≥45.0001",
    ),
    Variable(
        "rain_7d",
        "7일 누적 강수량",
        "W",
        0.03,
        "mm",
        ((">", 30), (">", 15), (">", 5), (">", 1)),
        "≥30.0001 / 15.0001~30 / 5.0001~15 / 1.0001~5 / ≤1",
    ),
    Variable(
        "elevation",
        "고도",
        "T",
        0.02,
        "m",
        (("<=", 100), ("<=", 200), ("<=", 400), ("<=", 1000)),
        "≤100 / 100.0001~200 / 200.0001~400 / 400.0001~1,000 / ≥1,000.0001",
    ),
    Variable(
        "slope",
        "경사도",
        "T",
        0.08,
        "°",
        (("<", 10), ("<", 20), ("<", 30), ("<", 40)),
        "≤9.99999 / 10~19.99999 / 20~29.99999 / 30~39.99999 / ≥40",
    ),
    Variable(
        "aspect",
        "사면방향",
        "T",
        0.06,
        "°",
        None,
        "337.5001~22.5 / 22.5001~112.5 / 247.5001~337.5 / 112.5001~167.5, 202.5001~247.5"
        " / 167.5001~202.5",
    ),
    Variable(
        "curvature",
        "곡률",
        "T",
        0.04,
        "1/100 m",
        (("<=", -0.3), ("<=", -0.1), ("<", 0.1), ("<", 0.3)),
        "≤-0.3 / -0.29999~-0.1 / -0.09999~+0.09999 / +0.1~+0.29999 / ≥+0.3",
    ),
    Variable(
        "tpi",
        "지형위치지수",
        "T",
        0.02,
        "m",
        (("<=", -50), ("<=", -15), ("<", 15), ("<", 50)),
        "≤-50 / -49.9999~-15 / -14.9999~+14.9999 / +15~+49.9999 / ≥+50",
    ),
    Variable(
        "water_dist",
        "수계와의 거리",
        "T",
        0.02,
        "km",
        (("<", 0.05), ("<", 0.2), ("<", 0.5), ("<", 1.0)),
        "≤0.049999 / 0.05~0.19999 / 0.2~0.499999 / 0.5~0.99999 / ≥1.0",
    ),
    Variable(
        "complexity",
        "지형복잡도",
        "T",
        0.03,
        "m",
        (("<=", 20), ("<=", 40), ("<=", 60), ("<=", 80)),
        "≤20 / 20.0001~40 / 40.0001~60 / 60.0001~80 / ≥80.0001",
    ),
    Variable(
        "fuel_type", "수종종류", "F", 0.04, "", None, "활엽수림 / 혼효림 / 관목림 / 침엽수림 / 초지"
    ),
    Variable(
        "fuel_load",
        "산림밀도/연료량",
        "F",
        0.05,
        "t/ha",
        (("<=", 10), ("<=", 30), ("<=", 50), ("<=", 80)),
        "≤10 / 10.0001~30 / 30.0001~50 / 50.0001~80 / ≥80.0001",
    ),
    Variable(
        "fuel_depth",
        "지표면 연료깊이",
        "F",
        0.04,
        "cm",
        (("<=", 2), ("<=", 5), ("<=", 10), ("<=", 20)),
        "≤2 / 2.0001~5 / 5.0001~10 / 10.0001~20 / ≥20.0001",
    ),
    Variable(
        "moisture",
        "수분함량",
        "F",
        0.06,
        "%",
        ((">", 25), (">", 20), (">", 15), (">", 10)),
        "≥25.0001 / 20.0001~25 / 15.0001~20 / 10.0001~15 / ≤10",
    ),
    Variable(
        "stand_age",
        "평균수령",
        "F",
        0.02,
        "년",
        (("<=", 5), ("<=", 15), ("<=", 30), ("<=", 60)),
        "≤5 / 5.0001~15 / 15.0001~30 / 30.0001~60 / ≥60.0001",
    ),
    Variable(
        "canopy_height",
        "수관높이",
        "F",
        0.02,
        "m",
        ((">", 20), (">", 15), (">", 10), (">", 6)),
        "≥20.0001 / 15.0001~20 / 10.0001~15 / 6.0001~10 / ≤6",
    ),
    Variable(
        "canopy_cover",
        "수관피복률",
        "F",
        0.02,
        "%",
        (("<=", 20), ("<=", 40), ("<=", 60), ("<=", 80)),
        "≤20 / 20.0001~40 / 40.0001~60 / 60.0001~80 / ≥80.0001",
    ),
    Variable(
        "vulnerable",
        "취약계층 수",
        "I",
        0.04,
        "명",
        (("<=", 50), ("<=", 200), ("<=", 500), ("<=", 999)),
        "≤50 / 51~200 / 201~500 / 501~999 / ≥1,000",
    ),
    Variable(
        "station_dist",
        "소방서와의 거리",
        "I",
        0.03,
        "km",
        (("<=", 3), ("<=", 7), ("<=", 12), ("<=", 20)),
        "≤3 / 3.0001~7 / 7.0001~12 / 12.0001~20 / ≥20.0001",
    ),
)

DROPPED_KEYS = ("curvature", "tpi", "complexity")
MERGED_INTO = {"complexity": "slope"}
CSV_BY_KEY: dict[str, Variable] = {v.key: v for v in CSV_VARIABLES}


def _merged_weight(v: Variable) -> float:
    extra = sum(CSV_BY_KEY[k].weight for k, into in MERGED_INTO.items() if into == v.key)
    return round(v.weight + extra, 6)


VARIABLES: tuple[Variable, ...] = tuple(
    replace(v, weight=_merged_weight(v)) for v in CSV_VARIABLES if v.key not in DROPPED_KEYS
)
BY_KEY: dict[str, Variable] = {**CSV_BY_KEY, **{v.key: v for v in VARIABLES}}
GRID_KEYS = (
    "elevation", "slope", "aspect", "curvature", "tpi", "water_dist", "complexity",
    "fuel_type", "fuel_load", "fuel_depth", "stand_age", "canopy_height", "canopy_cover",
)  # fmt: skip
STATIC_KEYS = tuple(k for k in GRID_KEYS if k not in DROPPED_KEYS)
WEATHER_KEYS = ("temp", "precip", "wind", "humidity", "pressure", "ground_temp", "rain_7d")
AXES = {"W": "기상", "T": "지형", "F": "연료", "S": "규모", "I": "인프라", "E": "노출"}

EXPOSURE_VARIABLES: tuple[Variable, ...] = (
    Variable(
        "area", "예측 범위 면적", "S", 0.15, "ha", None,
        "10배마다 1등급(연속): 10 ha = 2(산림청 대응 1단계 시작), 100 ha = 3(2단계), 1,000 ha = 4, "
        "10,000 ha 이상 = 5, 1 ha 이하 = 1",
    ),
    Variable(
        "houses_1km", "예측 범위 1 km 안 주택 수", "E", 0.05, "동", None,
        "10배마다 1등급(연속): 0동 = 1, 9동 = 2, 99동 = 3, 999동 = 4, 9,999동 이상 = 5",
    ),
)  # fmt: skip
EXPOSURE_BY_KEY = {v.key: v for v in EXPOSURE_VARIABLES}

HAZARD_AXES = ("W", "T", "F", "S")
EXPOSURE_AXES = ("I", "E")
COMBINES = ("sqrt_hx", "mean")
DEFAULT_EXPOSURE = {v.key: v.weight for v in EXPOSURE_VARIABLES}
HOUSE_RADIUS_M = 1000.0


def area_grade(ha: float) -> float:
    return float(min(5.0, max(1.0, 2.0 + np.log10(max(ha, 1e-9) / 10.0))))


def houses_grade(n: float) -> float:
    return float(min(5.0, max(1.0, 1.0 + np.log10(1.0 + max(n, 0.0)))))


CSV_WEIGHT_SUM = round(sum(v.weight for v in VARIABLES), 6)

FUEL_TYPE_GRADE = {"활엽수림": 1, "혼효림": 2, "관목림": 3, "침엽수림": 4, "초지": 5, "비연소": 1}


def grade(key: str, values) -> np.ndarray:
    var = BY_KEY[key]
    if var.rule is None:
        raise ValueError(f"{key}는 구간 변수가 아니다(aspect_grade · FUEL_TYPE_GRADE를 쓴다)")
    v = np.asarray(values, dtype="float64")
    out = np.full(v.shape, 5.0)
    done = np.isnan(v)
    for g, (op, edge) in enumerate(var.rule, 1):
        hit = _OPS[op](v, edge) & ~done
        out[hit] = g
        done |= hit
    out[np.isnan(v)] = np.nan
    return out


def aspect_grade(aspect_deg, flat=None) -> np.ndarray:
    a = np.mod(np.asarray(aspect_deg, dtype="float64"), 360.0)
    out = np.select(
        [
            (a > 337.5) | (a <= 22.5),
            (a > 22.5) & (a <= 112.5),
            (a > 247.5) & (a <= 337.5),
            ((a > 112.5) & (a <= 167.5)) | ((a > 202.5) & (a <= 247.5)),
        ],
        [1.0, 2.0, 3.0, 4.0],
        5.0,
    )
    out[np.isnan(a)] = np.nan
    if flat is not None:
        out[np.asarray(flat, dtype=bool)] = 3.0
    return out
