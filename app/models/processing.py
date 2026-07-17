from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List


class ProcessingStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class VideoQuality(str, Enum):
    Q360 = "360"
    Q480 = "480"
    Q720 = "720"
    Q1080 = "1080"


@dataclass
class ProcessingJob:
    job_id: str
    episode_id: str
    video_url: str
    callback_url: Optional[str] = None
    priority: int = 0
    status: ProcessingStatus = ProcessingStatus.PENDING
    output_files: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None
    attempts: int = 0
    max_attempts: int = 3
    created_at: float = field(default_factory=lambda: __import__('time').time())
    started_at: Optional[float] = None
    completed_at: Optional[float] = None

    def mark_processing(self) -> None:
        self.status = ProcessingStatus.PROCESSING
        self.started_at = __import__('time').time()

    def mark_completed(self, output_files: Dict[str, Any]) -> None:
        self.status = ProcessingStatus.COMPLETED
        self.output_files = output_files
        self.completed_at = __import__('time').time()

    def mark_failed(self, error: str) -> None:
        self.status = ProcessingStatus.FAILED
        self.error_message = error
        self.completed_at = __import__('time').time()

    def retry(self) -> bool:
        if self.attempts < self.max_attempts:
            self.attempts += 1
            self.status = ProcessingStatus.PENDING
            return True
        return False