from fastapi import APIRouter, HTTPException, BackgroundTasks
from app.models.schemas import (
    ProcessVideoRequest,
    ProcessVideoResponse,
    JobStatusResponse,
)
from app.models.processing import ProcessingJob, ProcessingStatus
from app.config import settings

router = APIRouter()

jobs: dict[str, ProcessingJob] = {}


@router.post("/process", response_model=ProcessVideoResponse)
async def process_video(
    request: ProcessVideoRequest,
    background_tasks: BackgroundTasks,
):
    if request.job_id in jobs:
        existing_job = jobs[request.job_id]
        if existing_job.status == ProcessingStatus.PROCESSING:
            return ProcessVideoResponse(
                job_id=request.job_id,
                status="already_processing",
                message="Job is already being processed",
            )

    job = ProcessingJob(
        job_id=request.job_id,
        episode_id=request.episode_id,
        video_url=request.video_url,
        callback_url=request.callback_url,
    )
    jobs[request.job_id] = job

    background_tasks.add_task(process_video_task, job)

    return ProcessVideoResponse(
        job_id=request.job_id,
        status="queued",
        message="Video processing job queued successfully",
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    job = jobs[job_id]
    return JobStatusResponse(
        job_id=job.job_id,
        status=job.status.value,
        output_files=job.output_files if job.output_files else None,
    )


@router.get("/jobs")
async def list_jobs():
    return {
        "jobs": [
            {
                "job_id": job.job_id,
                "episode_id": job.episode_id,
                "status": job.status.value,
            }
            for job in jobs.values()
        ]
    }


async def process_video_task(job: ProcessingJob):
    import logging
    from app.ffmpeg.processor import ffmpeg_processor
    from app.storage.s3 import storage_service
    from app.utils.main_server import main_server_client

    logger = logging.getLogger(__name__)

    try:
        job.status = ProcessingStatus.PROCESSING
        await main_server_client.update_episode_status(job.episode_id, "PROCESSING")

        logger.info(f"Starting processing for job {job.job_id}")

        temp_dir = f"{settings.TEMP_DIR}/{job.job_id}"
        input_path = f"{temp_dir}/original.mp4"

        storage_service.download_file(job.video_url, input_path)

        output_dir = f"{temp_dir}/processed"
        hls_files = ffmpeg_processor.generate_hls(input_path, output_dir)

        thumbnail_path = f"{temp_dir}/thumbnail.jpg"
        ffmpeg_processor.generate_thumbnail(input_path, thumbnail_path)

        preview_dir = f"{temp_dir}/previews"
        preview_files = ffmpeg_processor.generate_previews(input_path, preview_dir)

        uploaded_files = {}
        for quality, file_path in hls_files.items():
            remote_key = f"processed/{job.episode_id}/{quality}"
            url = storage_service.upload_file(file_path, remote_key)
            uploaded_files[quality] = url

        thumbnail_key = f"thumbnails/{job.episode_id}/thumbnail.jpg"
        uploaded_files["thumbnail"] = storage_service.upload_file(
            thumbnail_path, thumbnail_key
        )

        for i, preview_path in enumerate(preview_files):
            preview_key = f"previews/{job.episode_id}/preview_{i + 1:03d}.jpg"
            storage_service.upload_file(preview_path, preview_key)

        job.output_files = uploaded_files
        job.status = ProcessingStatus.COMPLETED

        await main_server_client.update_episode_status(
            job.episode_id, "COMPLETED", uploaded_files
        )

        logger.info(f"Completed processing for job {job.job_id}")

    except Exception as e:
        logger.error(f"Failed to process job {job.job_id}: {e}")
        job.status = ProcessingStatus.FAILED
        await main_server_client.update_episode_status(job.episode_id, "FAILED")
