from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "PickForge API"
    database_url: str = f"sqlite:///{PROJECT_ROOT / 'backend' / 'pickforge.db'}"
    artifact_dir: Path = PROJECT_ROOT / "data" / "artifacts"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    redis_url: str | None = None
    auto_seed: bool = True
    brawl_stars_api_token: str | None = None
    brawl_stars_api_base_url: str = "https://api.brawlstars.com/v1"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
