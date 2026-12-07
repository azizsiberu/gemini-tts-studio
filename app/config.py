from functools import cached_property
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_api_key_file: str = ""
    google_genai_use_vertexai: bool = False
    google_cloud_project: str = ""
    google_cloud_location: str = ""
    google_application_credentials: str = ""
    vertex_api_key: str = ""
    admin_secret: str
    gemini_tts_model: str = "gemini-3.8-flash-lite-tts"
    allowed_models: str = "gemini-3.8-flash-lite-tts,gemini-3.8-flash-tts"
    max_text_chars: int = 2500
    chunk_max_chars: int = 800
    chunk_concurrency: int = 2
    chunk_gap_ms: int = 0
    gemini_timeout_s: float = 60
    gemini_max_retries: int = 4
    gemini_max_concurrency: int = 2
    gemini_rpm: int = 10
    gemini_per_key_concurrency: int = 1
    gemini_queue_timeout_s: float = 30
    gemini_max_queue: int = 16
    rate_limit_rpm: int = 20
    quota_chars_per_day: int = 50_000
    global_daily_cost_limit_usd: str = ""
    cost_per_1m_chars_usd: str = ""
    voice_id_anak_laki: str = ""
    voice_id_anak_perempuan: str = ""
    voice_id_lansia_laki: str = ""
    voice_id_lansia_perempuan: str = ""
    default_mode: str = ""
    mode_max_text_chars_audiobook: int = 20_000
    number_locale: str = "id"
    script_helper_enabled: bool = False
    script_model: str = ""
    script_max_input_chars: int = 8000
    quota_script_chars_per_day: int = 20_000
    cache_enabled: bool = True
    cache_max_mb: int = 2000
    cache_ttl_days: int = 30
    database_path: str = "data/app.db"
    cors_origins: str = ""
    log_level: str = "INFO"
    port: int = 8000
    gemini_mock: bool = False
    style_locale: str = "id"
    allow_public_registration: bool = False
    private_mode: bool = True

    @field_validator("admin_secret")
    @classmethod
    def admin_secret_must_be_long(cls, value: str) -> str:
        if value is None or len(value) < 32:
            raise ValueError("ADMIN_SECRET wajib diisi, minimal 32 karakter")
        return value

    @field_validator("number_locale")
    @classmethod
    def locale_ok(cls, value: str) -> str:
        loc = (value or "id").lower()
        if loc not in {"id", "en"}:
            raise ValueError("NUMBER_LOCALE harus id atau en")
        return loc

    def resolved_gemini_key(self) -> str:
        if self.gemini_api_key_file:
            path = Path(self.gemini_api_key_file)
            if path.is_file():
                return path.read_text(encoding="utf-8").strip()
        return (self.gemini_api_key or "").strip()

    def gemini_configured(self) -> bool:
        if self.google_genai_use_vertexai:
            has_project_loc = bool(
                self.google_cloud_project.strip() and self.google_cloud_location.strip()
            )
            has_key = bool(self.vertex_api_key.strip() or self.resolved_gemini_key())
            return has_project_loc or has_key
        return bool(self.resolved_gemini_key())

    def model_allowlist(self) -> list[str]:
        return [item.strip() for item in self.allowed_models.split(",") if item.strip()]

    def cost_table(self) -> dict[str, float]:
        table: dict[str, float] = {}
        raw = (self.cost_per_1m_chars_usd or "").strip()
        if not raw:
            return table
        for part in raw.split(","):
            if "=" not in part:
                continue
            name, amount = part.split("=", 1)
            table[name.strip()] = float(amount.strip())
        return table

    def cost_limit(self) -> float | None:
        raw = (self.global_daily_cost_limit_usd or "").strip()
        if not raw:
            return None
        return float(raw)

    def cors_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def voice_env(self) -> dict[str, str]:
        return {
            "VOICE_ID_ANAK_LAKI": self.voice_id_anak_laki,
            "VOICE_ID_ANAK_PEREMPUAN": self.voice_id_anak_perempuan,
            "VOICE_ID_LANSIA_LAKI": self.voice_id_lansia_laki,
            "VOICE_ID_LANSIA_PEREMPUAN": self.voice_id_lansia_perempuan,
        }

    @cached_property
    def cache_dir(self) -> Path:
        return Path(self.database_path).resolve().parent / "cache"
