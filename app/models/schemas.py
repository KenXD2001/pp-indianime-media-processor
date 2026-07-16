from pydantic import BaseModel
from typing import Optional


class ProcessVideoRequest(BaseModel):
    job_id: str
    episode_id: str
    video_url: str
    callback_url: str


class ProcessVideoResponse(BaseModel):
    job_id: str
    status: str
    message: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    progress: Optional[dict] = None
    output_files: Optional[dict] = None


class HealthResponse(BaseModel):
    status: str
    version: str
    ffmpeg_available: bool
