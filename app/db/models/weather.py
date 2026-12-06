from datetime import datetime

from sqlalchemy import REAL, BigInteger, CheckConstraint, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._types import created_at

WEATHER_SOURCES = ("KMA_NCST", "KMA_ULTRA", "KMA_VILLAGE", "ASOS")
OBSERVED = ("KMA_NCST", "ASOS")


class WeatherHour(Base):
    __tablename__ = "weather_hours"
    __table_args__ = (
        UniqueConstraint("location", "source", "issued_at", "at"),
        CheckConstraint(f"source IN {WEATHER_SOURCES}", name="weather_source"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    location: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(12))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    wind_dir: Mapped[float | None] = mapped_column(REAL)
    wind_speed: Mapped[float | None] = mapped_column(REAL)
    temp: Mapped[float | None] = mapped_column(REAL)
    humidity: Mapped[float | None] = mapped_column(REAL)
    precip: Mapped[float | None] = mapped_column(REAL)
    precip_text: Mapped[str | None] = mapped_column(String(20))
    fetched_at: Mapped[datetime] = created_at()
