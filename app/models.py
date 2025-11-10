"""Data models for the service."""

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class ModelSpec(BaseModel):
    """Specification for a model to be configured."""
    model: str = Field(..., description="Model identifier")
    config: Optional[Dict[str, Any]] = Field(default=None)


class ModelStatus(BaseModel):
    """Status of a configured model."""
    name: str
    source: str
    configured: bool
    error: Optional[str] = None


class ConfigurationResult(BaseModel):
    """Result of a configuration operation."""
    success: bool
    models_configured: int
    models_failed: int
    details: Dict[str, ModelStatus]


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    model_runner_available: bool
    configured_models: int
