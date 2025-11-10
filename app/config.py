"""Configuration settings for the model-runner-config service."""

import json
from typing import Any, Dict

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    model_runner_url: str = Field(
        default="http://model-runner:8000",
        description="URL of the model-runner service",
    )

    models_config: str = Field(
        default='{"models":{}}',
        description="JSON configuration of models to set up",
    )

    max_retry_attempts: int = Field(default=5)
    retry_wait_min: float = Field(default=1.0)
    retry_wait_max: float = Field(default=30.0)
    configure_on_startup: bool = Field(default=True)
    startup_delay: float = Field(default=5.0)

    def get_models_dict(self) -> Dict[str, Any]:
        """Parse and return the models configuration as a dictionary."""
        try:
            config = json.loads(self.models_config)
            return config.get("models", {})
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid MODELS_CONFIG JSON: {e}") from e


settings = Settings()
