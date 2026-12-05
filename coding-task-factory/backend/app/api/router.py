"""API routers."""

from fastapi import APIRouter

from app.api.challenges import router as challenges_router
from app.api.dashboard import router as dashboard_router
from app.api.health import router as health_router
from app.api.repositories import router as repositories_router

api_router = APIRouter()
api_router.include_router(health_router)

api_base_router = APIRouter()
api_base_router.include_router(repositories_router)
api_base_router.include_router(challenges_router)
api_base_router.include_router(dashboard_router)
