"""Social router package combining friendship and activity interaction routes."""
from fastapi import APIRouter

from routers.social.friends import router as friends_router
from routers.social.interactions import router as interactions_router

router = APIRouter()
router.include_router(friends_router)
router.include_router(interactions_router)

__all__ = ["router"]
