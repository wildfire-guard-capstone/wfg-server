from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum, StrEnum

LARGE_FIRE_HA = 100.0
NATIONAL_HA = 1000.0
FOREST_SERVICE_HEAD = "산림청장"


class Level(IntEnum):
    LOCAL = 0
    SIDO = 1
    NATIONAL = 2


class ReasonKind(StrEnum):
    SPAN_SIDO = "span_sido"
    SPAN_SIGUNGU = "span_sigungu"
    AREA = "area"


@dataclass(frozen=True)
class Reason:
    kind: ReasonKind
    names: tuple[str, ...] = ()
    threshold_ha: float | None = None


@dataclass(frozen=True)
class Commander:
    level: Level
    title: str
    reasons: tuple[Reason, ...]


def head_title(region: str) -> str:
    for suffix, head in (("군", "수"), ("구", "청장"), ("시", "장"), ("도", "지사")):
        if region.endswith(suffix):
            return region + head
    raise ValueError(f"알 수 없는 지역 이름: {region}")


def decide_commander(area_ha: float, sido: Sequence[str], sigungu: Sequence[str]) -> Commander:
    if not sido or not sigungu:
        raise ValueError("범위는 시·도와 시·군·구에 하나 이상 걸쳐야 한다")
    conditions = (
        (Level.NATIONAL, len(sido) >= 2, Reason(ReasonKind.SPAN_SIDO, names=tuple(sido))),
        (Level.NATIONAL, area_ha >= NATIONAL_HA, Reason(ReasonKind.AREA, threshold_ha=NATIONAL_HA)),
        (Level.SIDO, len(sigungu) >= 2, Reason(ReasonKind.SPAN_SIGUNGU, names=tuple(sigungu))),
        (Level.SIDO, area_ha >= LARGE_FIRE_HA, Reason(ReasonKind.AREA, threshold_ha=LARGE_FIRE_HA)),
    )
    met = [(level, reason) for level, holds, reason in conditions if holds]
    level = max((lv for lv, _ in met), default=Level.LOCAL)
    reasons = tuple(r for lv, r in met if lv == level)
    if level is Level.NATIONAL:
        title = FOREST_SERVICE_HEAD
    elif level is Level.SIDO:
        title = head_title(sido[0])
    else:
        title = head_title(sigungu[0])
    return Commander(level, title, reasons)


def handover_steps(by_p: Sequence[Commander]) -> list[tuple[int, Commander]]:
    if not by_p:
        raise ValueError("지휘권자가 하나 이상 있어야 한다(0 = 현재 화선)")
    steps = []
    top = by_p[0]
    for p, c in enumerate(by_p[1:], start=1):
        if c.level > top.level:
            steps.append((p, c))
            top = c
    return steps
