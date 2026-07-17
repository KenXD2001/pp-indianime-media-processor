import os
import logging
from typing import Optional

from app.ffmpeg.processor import FFmpegProcessor

logger = logging.getLogger(__name__)


class ThumbnailProcessor:
    def __init__(self, ffmpeg_processor: FFmpegProcessor = None):
        self.ffmpeg = ffmpeg_processor

    async def generate_thumbnail(
        self,
        input_path: str,
        output_path: str,
        timestamp: str = "00:00:10",
        quality: int = 2,
    ) -> str:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        cmd = [
            "ffmpeg",
            "-i", input_path,
            "-ss", timestamp,
            "-vframes", "1",
            "-q:v", str(quality),
            output_path,
            "-y",
        ]

        import subprocess
        subprocess.run(cmd, check=True, capture_output=True)
        return output_path