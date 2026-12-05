"""Health check API endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import check_database_health, get_db
from app.schemas.health import AIProviderStatus, DatabaseStatus, HealthResponse
from app.services.ai_provider import get_ai_provider

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Service health check")
def health_check(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return service, database, and AI provider readiness status."""
    db_connected, db_dialect = check_database_health(db)
    ai_provider = get_ai_provider(settings)
    overall_status = "ok" if db_connected else "degraded"

    if not db_connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status=overall_status,
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc),
        database=DatabaseStatus(connected=db_connected, dialect=db_dialect),
        ai_provider=AIProviderStatus(
            provider=ai_provider.provider_name,
            configured=ai_provider.is_configured(),
        ),
    )
