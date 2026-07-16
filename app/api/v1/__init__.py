from fastapi import APIRouter
from app.api.v1.processing import router as processing_router
from app.api.v1.health import router as health_router

router = APIRouter()
router.include_router(health_router)
router.include_router(processing_router, prefix="/processing", tags=["processing"])
