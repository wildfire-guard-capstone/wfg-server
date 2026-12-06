import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.weather.base import KST, Weather, WeatherRequest, WeatherUnavailable, hour, hour_slots

URL = "https://apihub.kma.go.kr/api/typ01/url/kma_sfctm3.php"
COLS = {"wd": 2, "ws": 3, "ta": 11, "hm": 13, "rn": 15}


def _get_text(url: str) -> str:
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            return r.read().decode("euc-kr", errors="replace")
    except (urllib.error.URLError, TimeoutError) as e:
        raise WeatherUnavailable(f"기상청 API 허브 연결 실패: {type(e).__name__}") from None


def parse(text: str) -> dict[datetime, dict[str, float]]:
    out = {}
    for line in text.splitlines():
        cols = line.split()
        if not cols or line.startswith("#") or not cols[0].isdigit():
            continue
        at = datetime.strptime(cols[0], "%Y%m%d%H%M").replace(tzinfo=KST)
        vals = {k: float(cols[i]) for k, i in COLS.items()}
        out[at] = {k: (None if v <= -9 else v) for k, v in vals.items()}
    return out


SURFACE_COLS = {"pressure": 8, "rn": 15, "ground_temp": 36}
RAIN_HOURS = 168
MIN_ROWS = 160
LATEST_LAG_H = 3


def surface(
    auth_key: str,
    base_at: datetime,
    station: str = "278",
    get_text: Callable[[str], str] = _get_text,
) -> dict[str, float | str | None]:
    t0 = base_at.astimezone(KST).replace(minute=0, second=0, microsecond=0)
    earliest = t0 - timedelta(hours=LATEST_LAG_H)
    start = earliest - timedelta(hours=RAIN_HOURS - 1)
    url = f"{URL}?tm1={start:%Y%m%d%H%M}&tm2={t0:%Y%m%d%H%M}&stn={station}&help=0"
    rows: dict[datetime, list[str]] = {}
    for line in get_text(f"{url}&authKey={auth_key}").splitlines():
        cols = line.split()
        if cols and cols[0].isdigit() and len(cols) > SURFACE_COLS["ground_temp"]:
            rows[datetime.strptime(cols[0], "%Y%m%d%H%M").replace(tzinfo=KST)] = cols
    recent = [t for t in rows if earliest <= t <= t0]
    if not recent:
        raise WeatherUnavailable(
            f"지점 {station} 지상관측이 {earliest:%H}~{t0:%H}시에 없습니다(아직 안 올라옴)"
        )
    last = max(recent)
    week = {t: c for t, c in rows.items() if last - timedelta(hours=RAIN_HOURS - 1) <= t <= last}
    if len(week) < MIN_ROWS:
        raise WeatherUnavailable(f"지점 {station} 지상관측이 {len(week)}시간뿐입니다({RAIN_HOURS})")

    def value(t: datetime, key: str, missing: float) -> float | None:
        v = float(rows[t][SURFACE_COLS[key]]) if t in rows else missing
        return None if v <= missing else v

    def latest(key: str, missing: float) -> tuple[float | None, datetime | None]:
        for t in sorted(recent, reverse=True):
            if (v := value(t, key, missing)) is not None:
                return v, t
        return None, None

    pressure, p_at = latest("pressure", 0.0)
    ground, g_at = latest("ground_temp", -90.0)
    used = [t for t in (p_at, g_at) if t is not None]
    rain = sum(value(t, "rn", -0.1) or 0.0 for t in week)
    return {
        "station": station,
        "at": (min(used) if used else last).isoformat(),
        "pressure": pressure,
        "ground_temp": ground,
        "rain_7d": round(rain, 1),
    }


@dataclass(frozen=True)
class AsosObserved:
    auth_key: str
    station: str = "278"
    name: str = "asos"
    get_text: Callable[[str], str] = _get_text

    def fetch(self, request: WeatherRequest) -> Weather:
        slots = hour_slots(request.base_at)
        url = (
            f"{URL}?tm1={slots[0]:%Y%m%d%H%M}&tm2={slots[-1]:%Y%m%d%H%M}"
            f"&stn={self.station}&help=0&authKey={self.auth_key}"
        )
        rows = parse(self.get_text(url))
        hours, last = [], {}
        for t in slots:
            row = rows.get(t, {})
            vals = {k: row.get(k) if row.get(k) is not None else last.get(k) for k in COLS}
            if any(vals[k] is None for k in ("wd", "ws", "ta", "hm")):
                raise WeatherUnavailable(
                    f"지점 {self.station}의 {t:%Y-%m-%d %H:%M} 관측값이 없습니다"
                )
            last = vals
            precip = row.get("rn") or 0.0
            hours.append(
                hour(t, "관측", vals["wd"] * 10, vals["ws"], vals["ta"], vals["hm"], precip)
            )
        return {
            "source": "AWS_OBS",
            "issued_at": None,
            "location": {"stn": self.station},
            "hours": hours,
        }
