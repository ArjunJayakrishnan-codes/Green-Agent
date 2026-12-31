"""Environment-based configuration for GreenAgent."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    greenagent_env: str = "development"
    greenagent_log_level: str = "INFO"
    greenagent_host: str = "0.0.0.0"
    greenagent_port: int = 8000
    greenagent_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database
    database_url: str = "sqlite:///./data/greenagent.db"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_timeout_seconds: float = Field(default=300.0, gt=0)
    ollama_num_ctx: int = Field(default=4096, ge=256)
    ollama_num_predict: int | None = Field(default=768, ge=32, le=4096)
    ollama_keep_alive: str = "10m"

    # Configurable model tiers (no hardcoded model names elsewhere in codebase)
    model_small: str = "qwen2.5:0.5b"
    model_medium: str = "qwen2.5:3b"
    model_large: str = "qwen2.5:7b"
    model_fallback_order: str = ""

    # Routing & escalation (CPU-friendly default SLO; override via env)
    default_routing_policy: Literal["green_adaptive", "complexity_rule", "cascade_small", "largest_baseline", "smallest_only"] = (
        "green_adaptive"
    )
    max_escalations: int = Field(default=2, ge=0, le=5)
    default_quality_requirement: Literal["low", "standard", "high", "strict"] = "standard"
    default_p95_latency_slo_ms: float = Field(default=180000.0, gt=0)

    # Online carbon-budget management
    carbon_budget_g_per_hour: float = Field(default=10.0, ge=0)
    carbon_budget_dual_step: float = Field(default=0.15, ge=0)

    # Energy & Carbon measurement
    codecarbon_enabled: bool = True
    codecarbon_output_dir: str = "./data/codecarbon"
    codecarbon_country_iso_code: str = "IND"
    codecarbon_offline_mode: bool = True
    carbon_intensity_g_per_kwh_override: float | None = None
    carbon_intensity_default_g_per_kwh: float = Field(default=475.0, gt=0)
    cpu_tdp_watts_override: float | None = None

    @field_validator("carbon_intensity_g_per_kwh_override", "cpu_tdp_watts_override", mode="before")
    @classmethod
    def empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.greenagent_cors_origins.split(",") if o.strip()]

    @property
    def tier_models(self) -> list[tuple[str, str]]:
        """Ordered list of (tier_name, model_name) from smallest to largest."""
        return [
            ("small", self.model_small),
            ("medium", self.model_medium),
            ("large", self.model_large),
        ]

    @property
    def fallback_models(self) -> list[str]:
        if self.model_fallback_order.strip():
            return [m.strip() for m in self.model_fallback_order.split(",") if m.strip()]
        return [self.model_small, self.model_medium, self.model_large]

    def resolved_database_url(self) -> str:
        """Resolve relative sqlite paths against the repository root for predictable persistence."""
        if self.database_url.startswith("sqlite:///./"):
            rel_path = self.database_url[len("sqlite:///./") :]
            abs_path = (PROJECT_ROOT / rel_path).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_path.as_posix()}"
        if self.database_url.startswith("sqlite:///") and self.database_url != "sqlite:///:memory:":
            raw_path = Path(self.database_url[len("sqlite:///") :])
            if raw_path.parent:
                raw_path.parent.mkdir(parents=True, exist_ok=True)
        return self.database_url

    def resolved_codecarbon_dir(self) -> Path:
        raw = Path(self.codecarbon_output_dir)
        path = raw if raw.is_absolute() else (PROJECT_ROOT / raw).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
