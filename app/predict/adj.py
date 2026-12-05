"""ELMFIRE 확산속도 배율(adj) — 서비스 기본값과 환경 변수 ELMFIRE_ADJ 읽기."""

import math

DEFAULT_ADJ = 1.25
ENV_KEY = "ELMFIRE_ADJ"


def parse_adj(value: str | float | None) -> float:
    """환경 변수 값을 배율로. 비었으면 기본값, 0 이하 · 숫자 아님 · 무한이면 ValueError."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return DEFAULT_ADJ
    try:
        adj = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{ENV_KEY}는 숫자여야 합니다: {value!r}") from None
    if not math.isfinite(adj) or adj <= 0:
        raise ValueError(f"{ENV_KEY}는 0보다 큰 수여야 합니다: {value!r}")
    return adj
