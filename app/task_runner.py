from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
from typing import Dict, Any, Callable, Optional
from datetime import datetime
import asyncio
import logging
import uuid
import time
import os
import shutil
from pathlib import Path

from app.config import settings
from app.models.schemas import (
    ProcessVideoRequest,
    ProcessVideoResponse,
    JobStatusResponse,
)
from app.stores.job_queue import job_queue, ProcessingJob, JobStatus
from app.ffmpeg.processor import FFmpegProcessor, get_ffmpeg_processor
from app.storage.s3 import storage_service
from app.utils.main_server import main_server_client
from app.utils.disk_manager import DiskManager, init_disk_manager

logger = logging.getLogger(__name__)

router = APIRouter()


def get_disk_manager_instance() -> DiskManager:
    from app.utils.disk_manager import disk_manager
    if disk_manager is None:
        from app.config import settings
        return init_disk_manager(settings)
    return disk_manager


def get_ffmpeg_processor_instance() -> FFmpegProcessor:
    from app.config import settings
    return get_ffmpeg_processor(settings)


async def process_video_task(job: ProcessingJob):
    temp_dir = None
    cleanup_required = True
    dm = get_disk_manager_instance()

    try:
        job.status = JobStatus.PROCESSING
        job.started_at = time.time()
        job_queue.update_job(job.job_id, status=JobStatus.PROCESSING)

        await main_server_client.update_episode_status(
            job.episode_id, "PROCESSING"
        )

        logger.info(f"Processing job {job.job_id} for episode {job.episode_id}")

        temp_dir = dm.get_job_dir(job.job_id)
        temp_dir.mkdir(parents=True, exist_ok=True)

        input_path = temp_dir / "original.mp4"

        video_url = job.video_url
        s3_key = None
        if video_url.startswith("http"):
            from urllib.parse import urlparse
            parsed = urlparse(video_url)
            s3_key = parsed.path.lstrip("/")
            bucket_prefix = f"{storage_service.bucket}/"
            if s3_key.startswith(bucket_prefix):
                s3_key = s3_key[len(bucket_prefix):]
        else:
            s3_key = video_url

        if not s3_key:
            raise ValueError(f"Could not extract S3 key from URL: {video_url}")

        logger.info(f"Downloading from S3 key: {s3_key}")

        max_retries = settings.MAX_DOWNLOAD_RETRIES
        for attempt in range(max_retries):
            try:
                storage_service.download_file(s3_key, str(input_path))
                logger.info(f"Downloaded {s3_key} to {input_path}")
                break
            except Exception as e:
                logger.warning(f"Download attempt {attempt + 1} failed: {e}")
                if attempt == max_retries - 1:
                    raise
                await asyncio.sleep(2 ** attempt)

        output_dir = temp_dir / "processed"

        ffmpeg = get_ffmpeg_processor_instance()
        loop = asyncio.get_event_loop()

        try:
            hls_files = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    ffmpeg.generate_hls,
                    str(input_path),
                    str(output_dir),
                ),
                timeout=settings.JOB_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError:
            raise RuntimeError("HLS generation timeout")

        if not hls_files or all(
            q == "master" for q in hls_files.keys()
        ):
            raise RuntimeError("HLS generation failed for all qualities")

        thumbnail_path = temp_dir / "thumbnail.jpg"
        try:
            await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    ffmpeg.generate_thumbnail,
                    str(input_path),
                    str(thumbnail_path),
                ),
                timeout=120
            )
        except (asyncio.TimeoutError, Exception) as e:
            logger.warning(f"Thumbnail generation failed: {e}")

        preview_dir = temp_dir / "previews"
        preview_files = []
        try:
            preview_files = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    ffmpeg.generate_previews,
                    str(input_path),
                    str(preview_dir),
                ),
                timeout=600
            )
        except asyncio.TimeoutError:
            logger.warning("Preview generation timeout")

        uploaded_files = {}

        for quality, file_path in hls_files.items():
            if quality == "master":
                continue
            remote_key = f"processed/{job.episode_id}/{quality}"
            url = storage_service.upload_file(str(file_path), remote_key)
            uploaded_files[quality] = url

        if "master" in hls_files:
            master_path = hls_files["master"]
            if isinstance(master_path, (str, Path)):
                remote_key = f"processed/{job.episode_id}/master.m3u8"
                uploaded_files["master"] = storage_service.upload_file(
                    str(master_path), remote_key
                )

        if thumbnail_path.exists():
            thumbnail_key = f"thumbnails/{job.episode_id}/thumbnail.jpg"
            uploaded_files["thumbnail"] = storage_service.upload_file(
                str(thumbnail_path), thumbnail_key
            )

        for i, preview_path in enumerate(preview_files):
            preview_key = f"previews/{job.episode_id}/preview_{i + 1:03d}.jpg"
            storage_service.upload_file(str(preview_path), preview_key)

        job.output_files = uploaded_files
        job.status = JobStatus.COMPLETED
        job.completed_at = time.time()
        job_queue.update_job(job.job_id, status=JobStatus.COMPLETED, output_files=uploaded_files)

        await main_server_client.update_episode_status(
            job.episode_id, "COMPLETED", uploaded_files
        )

        logger.info(f"Job {job.job_id} completed successfully for episode {job.episode_id}")
        cleanup_required = False

    except Exception as e:
        logger.error(f"Job {job.job_id} failed: {e}")
        job.error_message = str(e)
        job.status = JobStatus.FAILED
        job_queue.update_job(job.job_id, status=JobStatus.FAILED, error_message=str(e))

        try:
            await main_server_client.update_episode_status(
                job.episode_id, "FAILED", error=str(e)
            )
        except Exception as cb_e:
            logger.error(f"Failed to notify main server: {cb_e}")

    finally:
        if cleanup_required and temp_dir and temp_dir.exists():
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
                logger.info(f"Cleaned up temp dir for job {job.job_id}")
            except Exception as e:
                logger.warning(f"Failed to cleanup temp dir: {e}")