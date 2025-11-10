"""Application settings using Pydantic Settings (v2-friendly).
Enterprise-style central configuration with extra env vars ignored.
"""
from __future__ import annotations
from functools import lru_cache

try:
    # Prefer pydantic-settings (v2)
    from pydantic_settings import BaseSettings, SettingsConfigDict  # type: ignore
    from pydantic import Field  # type: ignore
    V2 = True
except Exception:  # pragma: no cover
    # Fallback to pydantic BaseSettings (v1-style); extra handling limited
    from pydantic import BaseSettings, Field  # type: ignore
    SettingsConfigDict = dict  # type: ignore
    V2 = False


class AppSettings(BaseSettings):  # type: ignore
    app_env: str = Field("dev", alias="APP_ENV")
    log_level: str = Field("INFO", alias="LOG_LEVEL")
    json_logs: bool = Field(False, alias="JSON_LOGS")
    otel_enable: bool = Field(False, alias="OTEL_ENABLE")
    otel_service_name: str = Field("motion-comic-api", alias="OTEL_SERVICE_NAME")

    # In v2, model_config replaces inner Config; ignore unknown env keys
    if V2:
        model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")  # type: ignore
    else:  # pragma: no cover
        class Config:  # type: ignore
            env_file = ".env"
            case_sensitive = False


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    return AppSettings()  # type: ignore
