from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import WeatherHour
from app.db.models.weather import OBSERVED
from app.weather.kma import grid


def grid_location(site: tuple[float, float]) -> str:
    nx, ny = grid(*site)
    return f"grid:{nx},{ny}"


def save_hours(session: Session, rows: list[dict[str, Any]]) -> None:
    if rows:
        stmt = (
            insert(WeatherHour)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["location", "source", "issued_at", "at"])
        )
        session.execute(stmt)


def observation(session: Session, location: str, at: datetime) -> WeatherHour | None:
    return session.scalar(
        select(WeatherHour)
        .where(
            WeatherHour.location == location,
            WeatherHour.source.in_(OBSERVED),
            WeatherHour.at == at,
        )
        .limit(1)
    )


def latest_observation(session: Session, location: str) -> WeatherHour | None:
    return session.scalar(
        select(WeatherHour)
        .where(WeatherHour.location == location, WeatherHour.source.in_(OBSERVED))
        .order_by(WeatherHour.at.desc())
        .limit(1)
    )
