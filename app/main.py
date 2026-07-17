import logging
import logging.config
import sys
import shutil
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api import api_router
from app.ffmpeg.processor import get_ffmpeg_processor

PROJECT_ROOT = Path(__file__).parent.parent
LOG_FILE = PROJECT_ROOT / "process-server.log"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {
            "format": LOG_FORMAT,
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "default",
            "stream": "ext://sys.stdout",
        },
        "file": {
            "class": "logging.FileHandler",
            "formatter": "default",
            "filename": str(LOG_FILE),
            "mode": "w",
            "encoding": "utf-8",
        },
    },
    "root": {
        "level": "INFO",
        "handlers": ["console", "file"],
    },
    "loggers": {
        "uvicorn": {"level": "INFO", "propagate": False, "handlers": ["console", "file"]},
        "uvicorn.error": {"level": "INFO", "propagate": False, "handlers": ["console", "file"]},
        "uvicorn.access": {"level": "WARNING", "propagate": False, "handlers": ["console", "file"]},
        "watchfiles": {"level": "WARNING", "propagate": False, "handlers": ["console", "file"]},
    },
}

logging.config.dictConfig(LOG_CONFIG)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")

    try:
        ffmpeg_processor = get_ffmpeg_processor(settings)
        if ffmpeg_processor.check_ffmpeg():
            logger.info("FFmpeg available")
        else:
            logger.warning("FFmpeg not available")

        temp_path = Path(settings.TEMP_DIR)
        temp_path.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(str(temp_path))
        logger.info(
            f"Temp dir: {temp_path} | Disk usage: {usage.used / usage.total * 100:.1f}%"
        )

        logger.info("Media processor ready")

    except Exception as e:
        logger.error(f"Startup error: {e}")
        raise

    yield

    logger.info("Shutting down media processor")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Media processing service for PP Indianime - FastAPI + FFmpeg",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS.split(",") if settings.CORS_ORIGINS != "*" else ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix="/api")

    @app.get("/")
    async def root():
        return {
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
        }

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        workers=1,
        log_config=LOG_CONFIG,
    )