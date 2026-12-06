import math

DEFAULT_ADJ = 1.25
ENV_KEY = "ELMFIRE_ADJ"


def parse_adj(value: str | float | None) -> float:
    if value is None or (isinstance(value, str) and not value.strip()):
        return DEFAULT_ADJ
    try:
        adj = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{ENV_KEY}는 숫자여야 합니다: {value!r}") from None
    if not math.isfinite(adj) or adj <= 0:
        raise ValueError(f"{ENV_KEY}는 0보다 큰 수여야 합니다: {value!r}")
    return adj
