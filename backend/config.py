"""Application configuration loaded from environment / .env.

All settings use the ``EAH_`` prefix. Defaults keep the application fully
functional offline: SQLite database, mock LLM provider, mock integrations.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EAH_", env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: str = "development"
    database_path: str = "data/automation_hub.db"
    session_ttl_hours: int = 12

    # LLM
    llm_provider: str = "mock"  # mock | openai_compatible
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 30.0
    llm_input_cost_per_1k: float = 0.00015
    llm_output_cost_per_1k: float = 0.0006

    # Classification
    rule_confidence_threshold: float = 0.80
    llm_confidence_threshold: float = 0.70
    llm_max_retries: int = 1

    # Rate limiting
    rate_limit_per_minute: int = 120
    assistant_rate_limit_per_minute: int = 20

    # Optional Microsoft integrations (empty => mock mode)
    teams_webhook_url: str = ""
    power_automate_webhook_url: str = ""
    graph_tenant_id: str = ""
    graph_client_id: str = ""
    graph_client_secret: str = ""
    sharepoint_site_id: str = ""
    sharepoint_list_id: str = ""
    powerbi_push_url: str = ""
    copilot_agent_url: str = ""

    def resolved_database_path(self) -> Path:
        p = Path(self.database_path)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
