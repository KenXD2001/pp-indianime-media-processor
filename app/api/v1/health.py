from fastapi import APIRouter, Depends
from typing import Optional
import logging
from datetime import datetime
import platform
import sys

from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "service": settings.APP_NAME,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/health/detailed")
async def health_detailed():
    checks = {}

    try:
        import shutil
        usage = shutil.disk_usage(settings.TEMP_DIR)
        checks["disk"] = {
            "total_gb": round(usage.total / (1024**3), 2),
            "used_gb": round(usage.used / (1024**3), 2),
            "free_gb": round(usage.free / (1024**3), 2),
            "ok": usage.free > 1024**3,
        }
    except Exception as e:
        checks["disk"] = {"ok": False, "error": str(e)}

    try:
        ffmpeg_available = False
        from app.ffmpeg.processor import get_ffmpeg_processor
        ffmpeg = get_ffmpeg_processor()
        ffmpeg_available = ffmpeg.check_ffmpeg()
        checks["ffmpeg"] = {"ok": ffmpeg_available}
    except Exception as e:
        checks["ffmpeg"] = {"ok": False, "error": str(e)}

    try:
        import redis
        redis_client = redis.Redis.from_url(settings.REDIS_URL)
        redis_client.ping()
        checks["redis"] = {"ok": True}
    except Exception as e:
        checks["redis"] = {"ok": False, "error": str(e)}

    try:
        from app.storage.s3 import storage_service
        storage_service.s3.head_bucket(Bucket=storage_service.bucket)
        checks["storage"] = {"ok": True}
    except Exception as e:
        checks["storage"] = {"ok": False, "error": str(e)}

    all_ok = all(check.get("ok", True) for check in checks.values())

    return {
        "status": "healthy" if all_ok else "degraded",
        "version": settings.APP_VERSION,
        "service": settings.APP_NAME,
        "timestamp": datetime.utcnow().isoformat(),
        "python": f"{sys.version}",
        "platform": platform.system(),
        "checks": checks,
    }


@router.get("/metrics")
async def metrics():
    from app.stores.job_queue import job_queue

    stats = job_queue.get_stats()

    return {
        "jobs_total": stats.get("total_jobs", 0),
        "jobs_pending": stats.get("pending_count", 0),
        "jobs_processing": stats.get("processing_count", 0),
        "jobs_completed": stats.get("completed_count", 0),
        "jobs_failed": stats.get("failed_count", 0),
        "timestamp": datetime.utcnow().isoformat(),
    }