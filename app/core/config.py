from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_DATABASE_URL = "postgresql+psycopg://user:password@localhost:5432/wfg"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str = ""
    postgres_user: str | None = None
    postgres_password: str | None = None
    postgres_db: str | None = None
    db_host: str = "localhost"
    db_port: int = 5432

    data_root: Path = Path("./data")
    elmfire_bin: str = "elmfire_1.1"
    kma_api_key: str | None = None
    data_go_kr_api_key: str | None = None

    weather: str = "kma"
    weather_path: str | None = None
    weather_station: str = "278"

    cors_origins: list[str] = []

    predictor: str = "elmfire"
    predictor_path: str | None = None
    predictor_crs: int = 4326
    predictor_weather: str | None = None
    predictor_deck: str | None = None
    predictor_work_dir: str | None = None
    elmfire_adj: float | None = None
    predictor_weather_field: str = "stations"
    elmfire_worker_url: str | None = None
    elmfire_worker_timeout_s: float = 900
    proposal_writer: str = "agent"
    proposal_llm_timeout_s: float = 600
    risk_grid_dir: Path | None = None

    assistant: str = "rules"
    llm_url: str = "http://127.0.0.1:8001"
    llm_model: str = "exaone-4.5-33b-awq"
    llm_timeout_s: float = 120
    evidence_url: str | None = None
    correction_ttl_s: int = 600

    jwt_secret: str = ""
    jwt_expires_s: int = 86400

    @model_validator(mode="after")
    def _build_database_url(self) -> "Settings":
        if not self.database_url:
            parts = (self.postgres_user, self.postgres_password, self.postgres_db)
            if all(parts):
                user, password, db = (quote(p, safe="") for p in parts)
                self.database_url = (
                    f"postgresql+psycopg://{user}:{password}@{self.db_host}:{self.db_port}/{db}"
                )
            else:
                self.database_url = LOCAL_DATABASE_URL
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
