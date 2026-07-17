import os
import logging
from pathlib import Path
from typing import Optional, List
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    APP_NAME: str = "PP Indianime Media Processor"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = True

    HOST: str = "0.0.0.0"
    PORT: int = 8000

    MAIN_SERVER_URL: str = "http://localhost:8081"
    MAIN_SERVER_API_KEY: Optional[str] = None

    CORS_ORIGINS: str = "*"

    STORAGE_ENDPOINT: str = "http://localhost:4569"
    STORAGE_ACCESS_KEY: str = "minioadmin"
    STORAGE_SECRET_KEY: str = "minioadmin"
    STORAGE_BUCKET: str = "indianime-s3-bucket"
    STORAGE_REGION: str = "us-east-1"

    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_MAX_CONNECTIONS: int = 20

    TEMP_DIR: str = str(Path(__file__).resolve().parent.parent / "temp-op")
    MAX_TEMP_DIR_SIZE_GB: float = 10.0
    TEMP_CLEANUP_INTERVAL_SECONDS: int = 300

    FFMPEG_PATH: str = "ffmpeg"
    FFPROBE_PATH: str = "ffprobe"

    MAX_CONCURRENT_JOBS: int = 2
    MAX_CONCURRENT_QUALITIES: int = 2
    JOB_TIMEOUT_SECONDS: int = 7200

    ENABLE_PER_TITLE_ENCODING: bool = False
    TARGET_VMAF: float = 95.0
    MIN_VMAF: float = 90.0

    HEALTH_CHECK_INTERVAL: int = 30
    METRICS_PORT: int = 9090

    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"

    QUALITIES: List[str] = ["360", "480", "720", "1080"]
    HLS_SEGMENT_DURATION: int = 6
    HLS_PLAYLIST_TYPE: str = "vod"

    PREVIEW_COUNT: int = 10
    PREVIEW_INTERVAL_TYPE: str = "percentage"

    RETRY_MAX_ATTEMPTS: int = 3
    RETRY_BASE_DELAY: float = 5.0
    RETRY_MAX_DELAY: float = 300.0

    DEAD_LETTER_QUEUE_MAX_SIZE: int = 1000

    VIDEO_CODEC: str = "libx264"
    AUDIO_CODEC: str = "aac"
    PRESET: str = "fast"
    CRF: int = 23
    AUDIO_BITRATE: str = "128k"

    H26X_PRESET: str = "slow"
    NVENC_ENABLED: bool = False
    QSV_ENABLED: bool = False
    VAAPI_ENABLED: bool = False

    MAX_DOWNLOAD_RETRIES: int = 3
    DOWNLOAD_TIMEOUT_SECONDS: int = 300

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @field_validator("APP_VERSION")
    @classmethod
    def validate_version(cls, v: str) -> str:
        return v.lstrip("v")


def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def configure_logging():
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(),
        ]
    )
    return logging.getLogger(__name__)


log = configure_logging()