"""Health check response schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DatabaseStatus(BaseModel):
    """Database connectivity status."""

    connected: bool
    dialect: str


class AIProviderStatus(BaseModel):
    """Configured AI provider readiness metadata."""

    provider: str
    configured: bool


class HealthResponse(BaseModel):
    """System health check response payload."""

    status: Literal["ok", "degraded"]
    app_name: str
    version: str
    environment: str
    timestamp: datetime
    database: DatabaseStatus
    ai_provider: AIProviderStatus
