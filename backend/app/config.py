from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[2]


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    postgres_user: str = "aircontrol"
    postgres_password: str = ""
    postgres_db: str = "aircontrol"
    postgres_port: int = 5433
    # Optional video file used instead of the webcam (for testing).
    aircontrol_video_source: str | None = None

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host="127.0.0.1",
            port=self.postgres_port,
            database=self.postgres_db,
        )


config = Config()
