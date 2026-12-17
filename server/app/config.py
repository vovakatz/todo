from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    google_client_id: str
    google_client_secret: str
    session_secret: str = Field(min_length=32)
    base_url: str
    initial_admin_email: str | None = None
    database_path: Path = Path("/data/todo.db")
    app_name: str = "Family ToDo"
    static_dir: Path | None = None
    backups_enabled: bool = True
    backup_keep: int = 14
    sse_heartbeat_seconds: float = 25.0

    @field_validator("base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @property
    def https(self) -> bool:
        return self.base_url.startswith("https://")

    @property
    def backup_dir(self) -> Path:
        return self.database_path.parent / "backups"
