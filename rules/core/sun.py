from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import acos, cos, degrees, pi, radians, sin, tan

KST_MIN = 9 * 60


@dataclass(frozen=True)
class SunTimes:
    sunrise: datetime
    sunset: datetime


def sun_times(day: date, lat: float, lon: float) -> SunTimes:
    n = day.timetuple().tm_yday
    g = 2 * pi / 365 * (n - 1)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * cos(g)
        - 0.032077 * sin(g)
        - 0.014615 * cos(2 * g)
        - 0.040849 * sin(2 * g)
    )
    decl = (
        0.006918
        - 0.399912 * cos(g)
        + 0.070257 * sin(g)
        - 0.006758 * cos(2 * g)
        + 0.000907 * sin(2 * g)
        - 0.002697 * cos(3 * g)
        + 0.00148 * sin(3 * g)
    )
    phi = radians(lat)
    ha = degrees(acos(cos(radians(90.833)) / (cos(phi) * cos(decl)) - tan(phi) * tan(decl)))
    midnight = datetime(day.year, day.month, day.day)
    rise = 720 - 4 * (lon + ha) - eqtime + KST_MIN
    sets = 720 - 4 * (lon - ha) - eqtime + KST_MIN
    return SunTimes(
        midnight + timedelta(minutes=round(rise)), midnight + timedelta(minutes=round(sets))
    )


def is_night(t: datetime, lat: float, lon: float) -> bool:
    s = sun_times(t.date(), lat, lon)
    return not s.sunrise <= t < s.sunset


def next_events(t: datetime, lat: float, lon: float) -> tuple[datetime, datetime]:
    today, tomorrow = (
        sun_times(t.date(), lat, lon),
        sun_times(t.date() + timedelta(days=1), lat, lon),
    )
    sunset = today.sunset if t < today.sunset else tomorrow.sunset
    sunrise = today.sunrise if t < today.sunrise else tomorrow.sunrise
    return sunset, sunrise
