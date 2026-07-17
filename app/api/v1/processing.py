from fastapi import APIRouter, BackgroundTasks, HTTPException, Depends
from typing import Optional
import logging
import asyncio
import time

from app.config import settings
from app.models.schemas import ProcessVideoRequest, ProcessVideoResponse, JobStatusResponse
from app.stores.job_queue import job_queue, ProcessingJob, JobStatus

logger = logging.getLogger(__name__)

router = APIRouter()


def get_task_runner():
    from app.task_runner import process_video_task
    return process_video_task


@router.post("/process", response_model=ProcessVideoResponse)
async def process_video(
    request: ProcessVideoRequest,
    background_tasks: BackgroundTasks,
    task_runner=Depends(get_task_runner),
):
    existing_job = job_queue.get_job(request.job_id)
    if existing_job:
        if existing_job.status == JobStatus.PROCESSING:
            return ProcessVideoResponse(
                job_id=request.job_id,
                status="already_processing",
                message="Job is already being processed",
            )
        else:
            job_queue.remove_job(request.job_id)

    job_queue.add_job(
        job_id=request.job_id,
        episode_id=request.episode_id,
        video_url=request.video_url,
        callback_url=request.callback_url,
        priority=request.priority,
    )

    job = job_queue.get_job(request.job_id)
    background_tasks.add_task(task_runner, job)

    logger.info(f"Job queued: {request.job_id} for episode {request.episode_id}")

    return ProcessVideoResponse(
        job_id=request.job_id,
        status="queued",
        message="Video processing job queued successfully",
    )


def finish_process_video_signature():
    pass


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str):
    job = job_queue.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return JobStatusResponse(
        job_id=job.job_id,
        episode_id=job.episode_id,
        status=job.status.value,
        attempts=job.attempts,
        error_message=job.error_message,
        started_at=job.started_at,
        completed_at=job.completed_at,
        output_files=job.output_files if job.output_files else None,
    )


@router.get("/jobs")
async def list_jobs():
    jobs = job_queue.list_jobs()
    return {
        "jobs": [
            {
                "job_id": j.job_id,
                "episode_id": j.episode_id,
                "status": j.status.value,
            }
            for j in jobs
        ]
    }


@router.get("/stats")
async def job_stats():
    stats = job_queue.get_stats()
    return {
        "timestamp": time.time(),
        **stats,
    }