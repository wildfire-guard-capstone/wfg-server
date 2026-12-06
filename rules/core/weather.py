from collections.abc import Mapping
from dataclasses import dataclass

MEAN_HOURS = range(0, 6)


@dataclass(frozen=True)
class WindSummary:
    now_ms: float
    mean_0_5_ms: float


def summarize_wind(wind_ms: Mapping[int, float]) -> WindSummary:
    missing = [h for h in MEAN_HOURS if wind_ms.get(h) is None]
    if missing:
        raise ValueError(f"풍속 값이 없는 시간: {missing}")
    values = [wind_ms[h] for h in MEAN_HOURS]
    return WindSummary(now_ms=wind_ms[0], mean_0_5_ms=sum(values) / len(values))
