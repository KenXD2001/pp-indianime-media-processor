from enum import Enum


class ProcessingStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class VideoQuality(str, Enum):
    P360 = "360"
    P480 = "480"
    P720 = "720"
    P1080 = "1080"


class ProcessingJob:
    def __init__(
        self,
        job_id: str,
        episode_id: str,
        video_url: str,
        callback_url: str,
    ):
        self.job_id = job_id
        self.episode_id = episode_id
        self.video_url = video_url
        self.callback_url = callback_url
        self.status = ProcessingStatus.PENDING
        self.output_files: dict[str, str] = {}
