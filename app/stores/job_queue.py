import asyncio
import logging
import json
from datetime import datetime
from typing import Optional, Dict, Any, Callable
from dataclasses import dataclass, field, asdict
from enum import Enum
import uuid

logger = logging.getLogger(__name__)


class JobStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass
class ProcessingJob:
    job_id: str
    episode_id: str
    video_url: str
    callback_url: Optional[str] = None
    priority: int = 0
    status: JobStatus = JobStatus.PENDING
    output_files: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None
    attempts: int = 0
    max_attempts: int = 3
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())
    started_at: Optional[float] = None
    completed_at: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "episode_id": self.episode_id,
            "video_url": self.video_url,
            "callback_url": self.callback_url,
            "priority": self.priority,
            "status": self.status.value,
            "output_files": self.output_files,
            "error_message": self.error_message,
            "attempts": self.attempts,
            "max_attempts": self.max_attempts,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ProcessingJob":
        job = cls(
            job_id=data["job_id"],
            episode_id=data["episode_id"],
            video_url=data["video_url"],
            callback_url=data.get("callback_url"),
            priority=data.get("priority", 0),
        )
        job.status = JobStatus(data.get("status", "PENDING"))
        job.output_files = data.get("output_files", {})
        job.error_message = data.get("error_message")
        job.attempts = data.get("attempts", 0)
        job.max_attempts = data.get("max_attempts", 3)
        job.created_at = data.get("created_at", datetime.now().timestamp())
        job.started_at = data.get("started_at")
        job.completed_at = data.get("completed_at")
        return job


class JobQueue:
    def __init__(self, redis_client=None):
        self._jobs: Dict[str, ProcessingJob] = {}
        self._redis = redis_client
        self._queue_lock = asyncio.Lock()
        self._workers: Dict[str, asyncio.Task] = {}
        self._running = False
        self._max_concurrent: int = 2

    def add_job(
        self,
        episode_id: str,
        video_url: str,
        callback_url: Optional[str] = None,
        priority: int = 0,
        job_id: Optional[str] = None,
    ) -> str:
        job_id = job_id or str(uuid.uuid4())
        job = ProcessingJob(
            job_id=job_id,
            episode_id=episode_id,
            video_url=video_url,
            callback_url=callback_url,
            priority=priority,
        )
        self._jobs[job_id] = job
        logger.info(f"Job {job_id} added for episode {episode_id}")
        return job_id

    def get_job(self, job_id: str) -> Optional[ProcessingJob]:
        return self._jobs.get(job_id)

    def update_job(self, job_id: str, **kwargs) -> bool:
        if job_id not in self._jobs:
            return False
        job = self._jobs[job_id]
        for key, value in kwargs.items():
            if hasattr(job, key):
                setattr(job, key, value)
        self._save_job(job_id)
        return True

    def remove_job(self, job_id: str) -> bool:
        if job_id in self._jobs:
            del self._jobs[job_id]
            return True
        return False

    def list_jobs(self, status_filter: Optional[JobStatus] = None) -> list:
        jobs = list(self._jobs.values())
        if status_filter:
            jobs = [j for j in jobs if j.status == status_filter]
        return jobs

    def _save_job(self, job_id: str):
        if self._redis:
            job = self._jobs.get(job_id)
            if job:
                self._redis.setex(f"job:{job_id}", 86400, json.dumps(job.to_dict()))

    def _load_job(self, job_id: str) -> Optional[ProcessingJob]:
        if self._redis:
            data = self._redis.get(f"job:{job_id}")
            if data:
                return ProcessingJob.from_dict(json.loads(data))
        return None

    def get_pending_jobs(self, limit: int = 100) -> list:
        pending = [
            job for job in self._jobs.values()
            if job.status == JobStatus.PENDING
        ]
        pending.sort(key=lambda j: j.priority, reverse=True)
        return pending[:limit]

    def get_stats(self) -> dict:
        stats = {"total_jobs": len(self._jobs)}
        for status in JobStatus:
            stats[f"{status.value}_count"] = sum(
                1 for j in self._jobs.values() if j.status == status
            )
        return stats


job_queue = JobQueue()