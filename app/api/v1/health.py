from fastapi import APIRouter
from app.models.schemas import HealthResponse
from app.config import settings
from app.ffmpeg.processor import ffmpeg_processor

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        status="healthy",
        version=settings.APP_VERSION,
        ffmpeg_available=ffmpeg_processor.check_ffmpeg(),
    )
