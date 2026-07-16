from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    APP_NAME: str = "PP Indianime Media Processor"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    HOST: str
    PORT: int

    MAIN_SERVER_URL: str
    MAIN_SERVER_API_KEY: Optional[str] = None

    CORS_ORIGINS: str

    STORAGE_ENDPOINT: str
    STORAGE_ACCESS_KEY: str
    STORAGE_SECRET_KEY: str
    STORAGE_BUCKET: str
    STORAGE_REGION: str

    TEMP_DIR: str

    FFMPEG_PATH: str
    FFPROBE_PATH: str

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
