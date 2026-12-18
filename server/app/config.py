from pathlib import Path
from zoneinfo import ZoneInfo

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
    gmail_address: str | None = None
    gmail_app_password: str | None = None
    timezone: str = "UTC"

    @field_validator("base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("gmail_address", "gmail_app_password")
    @classmethod
    def _strip_spaces(cls, value: str | None) -> str | None:
        # Google shows app passwords as "abcd efgh ijkl mnop"; the spaces aren't part of them.
        return "".join(value.split()) or None if value else None

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError, OSError) as exc:
            raise ValueError(f"TIMEZONE {value!r} is unknown; use a name like America/New_York") from exc
        return value

    @property
    def reminders_enabled(self) -> bool:
        return bool(self.gmail_address and self.gmail_app_password)

    @property
    def https(self) -> bool:
        return self.base_url.startswith("https://")

    @property
    def backup_dir(self) -> Path:
        return self.database_path.parent / "backups"
