from datetime import datetime, timedelta
from enum import StrEnum

MAX_P = 8


def _check_p(p: int) -> None:
    if not 0 <= p <= MAX_P:
        raise ValueError(f"P 번호는 0 ~ {MAX_P}이어야 한다: {p}")


def p_time(base_at: datetime, p: int) -> datetime:
    _check_p(p)
    return base_at + timedelta(hours=p)


def clock(t: datetime, base_at: datetime) -> str:
    text = t.strftime("%H:%M")
    days = (t.date() - base_at.date()).days
    if days == 0:
        return text
    if days == 1:
        return f"다음 날 {text}"
    raise ValueError(f"0시와 날짜가 {days}일 차이 난다: {t}")


def p_clock(base_at: datetime, p: int) -> str:
    return clock(p_time(base_at, p), base_at)


NOW = "지금"


def p_until(base_at: datetime, p: int) -> str:
    return NOW if p == 0 else p_clock(base_at, p)


def p_from(base_at: datetime, p: int) -> str | None:
    return None if p == 0 else p_clock(base_at, p - 1)


WEEKDAYS = ("월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일")


def weekday(t: datetime) -> str:
    return WEEKDAYS[t.weekday()]


def round1(value: float) -> int | float:
    rounded = round(value, 1)
    return int(rounded) if rounded == int(rounded) else rounded


def num_text(value: float) -> str:
    return f"{round1(value):,}"


class Zone(StrEnum):
    BURNING = "burning"
    P5 = "p5"
    P8 = "p8"


def zone_of(p: int) -> Zone:
    _check_p(p)
    if p == 0:
        return Zone.BURNING
    return Zone.P5 if p <= 5 else Zone.P8
