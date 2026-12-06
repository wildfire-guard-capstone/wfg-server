from dataclasses import dataclass
from enum import IntEnum, StrEnum


class Stage(IntEnum):
    INITIAL = 0
    STAGE1 = 1
    STAGE2 = 2


LABEL = {Stage.INITIAL: "초기 대응", Stage.STAGE1: "1단계", Stage.STAGE2: "2단계"}


AREA_HA = (10.0, 100.0)
WIND_MS = (3.0, 11.0)
FACILITY = (1, 20)


def _by(value: float, bounds: tuple[float, float]) -> Stage:
    if value >= bounds[1]:
        return Stage.STAGE2
    if value >= bounds[0]:
        return Stage.STAGE1
    return Stage.INITIAL


def by_area(area_ha: float) -> Stage:
    return _by(area_ha, AREA_HA)


def by_wind(wind_ms: float) -> Stage:
    return _by(wind_ms, WIND_MS)


def by_facility(count: int) -> Stage:
    return _by(count, FACILITY)


@dataclass(frozen=True)
class StageJudgment:
    stage: Stage
    by_area: Stage
    by_wind: Stage | None
    by_facility: Stage
    decided_by: tuple[str, ...]


def judge_stage(area_ha: float, wind_ms: float | None, facility: int) -> StageJudgment:
    factors = {
        "area": by_area(area_ha),
        "wind": None if wind_ms is None else by_wind(wind_ms),
        "facility": by_facility(facility),
    }
    known = {name: s for name, s in factors.items() if s is not None}
    stage = max(known.values())
    decided_by = () if stage is Stage.INITIAL else tuple(n for n, s in known.items() if s == stage)
    return StageJudgment(stage, factors["area"], factors["wind"], factors["facility"], decided_by)


def next_area_threshold(stage: Stage) -> float | None:
    return None if stage is Stage.STAGE2 else AREA_HA[stage]


class Change(StrEnum):
    NEW = "new"
    UP = "up"
    SAME = "same"
    DOWN = "down"


def stage_change(prev: Stage | None, now: Stage) -> Change:
    if prev is None:
        return Change.NEW
    if now > prev:
        return Change.UP
    if now < prev:
        return Change.DOWN
    return Change.SAME


class Trend(StrEnum):
    UP = "up"
    SAME = "same"
    DOWN = "down"


def stage_trend(now: Stage, p5: Stage) -> Trend:
    if p5 > now:
        return Trend.UP
    if p5 < now:
        return Trend.DOWN
    return Trend.SAME
