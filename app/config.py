from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    admin_secret: str
    gemini_api_key: str = ""
    gemini_api_key_file: str = ""
    gemini_mock: bool = False
    gemini_tts_model: str = "gemini-3.8-flash-lite-tts"
    allowed_models: str = "gemini-3.8-flash-lite-tts,gemini-3.8-flash-tts"
    max_text_chars: int = 2500
    chunk_max_chars: int = 800
    chunk_concurrency: int = 2
    chunk_gap_ms: int = 0
    gemini_timeout_s: float = 60
    gemini_max_retries: int = 3
    rate_limit_rpm: int = 20
    quota_chars_per_day: int = 50000
    global_daily_cost_limit_usd: float | None = None
    cost_per_1m_chars_usd: str = ""
    default_mode: str = ""
    mode_max_text_chars_audiobook: int = 20000
    number_locale: str = "id"
    script_helper_enabled: bool = False
    script_model: str = ""
    script_max_input_chars: int = 8000
    quota_script_chars_per_day: int = 20000
    cache_enabled: bool = True
    cache_max_mb: int = 2000
    cache_ttl_days: int = 30
    database_path: str = "data/app.db"
    cors_origins: str = ""
    log_level: str = "INFO"
    port: int = 8000

    @field_validator("admin_secret")
    @classmethod
    def admin_secret_must_be_long(cls, value: str) -> str:
        secret = (value or "").strip()
        if len(secret) < 32:
            raise ValueError("ADMIN_SECRET wajib diisi dan minimal 32 karakter")
        return secret

    @field_validator("number_locale")
    @classmethod
    def locale_ok(cls, value: str) -> str:
        locale = (value or "id").strip().lower()
        if locale not in {"id", "en"}:
            raise ValueError("NUMBER_LOCALE harus id atau en")
        return locale

    @property
    def allowed_model_list(self) -> list[str]:
        return [item.strip() for item in self.allowed_models.split(",") if item.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def cost_table(self) -> dict[str, float]:
        table: dict[str, float] = {}
        raw = (self.cost_per_1m_chars_usd or "").strip()
        if not raw:
            return table
        for part in raw.split(","):
            if "=" not in part:
                continue
            name, amount = part.split("=", 1)
            name = name.strip()
            if not name:
                continue
            table[name] = float(amount.strip())
        return table

    def resolved_gemini_key(self) -> str:
        if self.gemini_api_key.strip():
            return self.gemini_api_key.strip()
        if self.gemini_api_key_file:
            path = Path(self.gemini_api_key_file)
            if path.is_file():
                return path.read_text(encoding="utf-8").strip()
        return ""

    @property
    def gemini_configured(self) -> bool:
        return bool(self.resolved_gemini_key())

    @property
    def cache_dir(self) -> Path:
        return Path(self.database_path).resolve().parent / "cache"


def load_settings() -> Settings:
    return Settings()
