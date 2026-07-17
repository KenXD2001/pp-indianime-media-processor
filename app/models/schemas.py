from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any


class ProcessVideoRequest(BaseModel):
    job_id: str = Field(..., description="Unique job identifier")
    episode_id: str = Field(..., description="Episode ID from main server")
    video_url: str = Field(..., description="S3 URL or key for the original video")
    callback_url: Optional[str] = Field(
        None,
        description="Optional callback URL for completion notification"
    )
    priority: int = Field(0, ge=0, le=10, description="Job priority (0-10)")
    quality_options: Optional[List[str]] = Field(
        default=None,
        description="Specific qualities to process (default: all)"
    )


class ProcessVideoResponse(BaseModel):
    job_id: str
    status: str = Field(..., pattern="^(queued|already_processing)$")
    message: str


class JobStatusResponse(BaseModel):
    job_id: str
    episode_id: str
    status: str
    attempts: int = 0
    error_message: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    output_files: Optional[Dict[str, str]] = None


class HealthResponse(BaseModel):
    status: str
    version: str
    ffmpeg_available: bool


class JobStatsResponse(BaseModel):
    total_jobs: int
    pending_count: int
    processing_count: int
    completed_count: int
    failed_count: int


class ProcessingOptions(BaseModel):
    h264_preset: str = Field("fast", description="x264 preset")
    crf: int = Field(23, ge=18, le=51, description="CRF for quality")
    audio_bitrate: str = Field("128k", description="Audio bitrate")
    generate_thumbnails: bool = Field(True, description="Generate thumbnails")
    generate_previews: bool = Field(True, description="Generate preview images")
    thumbnail_interval: str = Field("00:00:10", description="Thumbnail timestamp")
    preview_count: int = Field(10, ge=1, le=30, description="Number of previews")


class JobListResponse(BaseModel):
    jobs: List[Dict[str, Any]]
    total: int