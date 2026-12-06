from pydantic import BaseModel

from app.schemas.common import DateTimeOut


class WeatherNowOut(BaseModel):
    observed_at: DateTimeOut
    source: str
    wind_dir: float | None
    wind_dir_name: str | None
    wind_speed: float | None
    temp: float | None
    humidity: float | None
    precip: float | None
    next_refresh_at: DateTimeOut | None
    stale: bool
