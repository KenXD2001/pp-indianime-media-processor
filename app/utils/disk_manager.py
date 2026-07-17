import os
import shutil
import logging
import asyncio
from pathlib import Path
from typing import List, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class DiskManager:
    def __init__(self, temp_dir: str, max_size_gb: float, cleanup_interval: int = 300):
        self.temp_dir = Path(temp_dir)
        self.max_size_gb = max_size_gb
        self.max_size_bytes = max_size_gb * 1024 * 1024 * 1024
        self.cleanup_interval = cleanup_interval
        self._cleanup_task = None

    def ensure_temp_dir(self):
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Temp directory ready: {self.temp_dir}")

    async def start_cleanup_loop(self):
        while True:
            try:
                await self.cleanup()
            except Exception as e:
                logger.error(f"Cleanup error: {e}")
            await asyncio.sleep(self.cleanup_interval)

    def cleanup(self) -> dict:
        """Clean up old processing directories and files."""
        stats = {
            "cleaned_directories": 0,
            "cleaned_files": 0,
            "freed_bytes": 0,
            "errors": 0
        }

        if not self.temp_dir.exists():
            return stats

        cutoff_time = datetime.now() - timedelta(hours=24)

        for item in self.temp_dir.iterdir():
            try:
                if item.is_dir():
                    if item.name.startswith("job_") or item.stat().st_mtime < cutoff_time.timestamp():
                        stats["freed_bytes"] += sum(f.stat().st_size for f in item.rglob("*") if f.is_file())
                        shutil.rmtree(item)
                        stats["cleaned_directories"] += 1
                elif item.is_file() and item.stat().st_mtime < cutoff_time.timestamp():
                    stats["freed_bytes"] += item.stat().st_size
                    item.unlink()
                    stats["cleaned_files"] += 1
            except Exception as e:
                logger.warning(f"Failed to clean {item}: {e}")
                stats["errors"] += 1

        logger.info(f"Cleanup completed: {stats}")
        return stats

    def get_usage(self) -> dict:
        """Get current disk usage."""
        if not self.temp_dir.exists():
            return {"total_bytes": 0, "used_bytes": 0, "free_bytes": 0}

        total_size = 0
        file_count = 0
        for item in self.temp_dir.rglob("*"):
            if item.is_file():
                total_size += item.stat().st_size
                file_count += 1

        return {
            "total_bytes": self.max_size_bytes,
            "used_bytes": total_size,
            "free_bytes": self.max_size_bytes - total_size,
            "file_count": file_count,
        }

    def cleanup_job(self, job_id: str) -> bool:
        """Clean up a specific job's temp directory."""
        job_dir = self.temp_dir / f"job_{job_id}"
        try:
            if job_dir.exists():
                shutil.rmtree(job_dir)
                logger.info(f"Cleaned up job {job_id}")
                return True
        except Exception as e:
            logger.error(f"Failed to cleanup job {job_id}: {e}")
        return False

    def check_space(self, estimated_size: int) -> bool:
        usage = self.get_usage()
        return usage["used_bytes"] + estimated_size <= self.max_size_bytes

    def get_job_dir(self, job_id: str) -> Path:
        return self.temp_dir / f"job_{job_id}"


disk_manager = None


def init_disk_manager(settings) -> DiskManager:
    global disk_manager
    disk_manager = DiskManager(
        temp_dir=settings.TEMP_DIR,
        max_size_gb=settings.MAX_TEMP_DIR_SIZE_GB,
        cleanup_interval=settings.TEMP_CLEANUP_INTERVAL_SECONDS,
    )
    disk_manager.ensure_temp_dir()
    return disk_manager