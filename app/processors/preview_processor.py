import os
import logging
from typing import List

from app.ffmpeg.processor import FFmpegProcessor

logger = logging.getLogger(__name__)


class PreviewProcessor:
    def __init__(self, ffmpeg_processor: FFmpegProcessor = None):
        self.ffmpeg = ffmpeg_processor

    async def generate_previews(
        self,
        input_path: str,
        output_dir: str,
        count: int = 10,
        interval_type: str = "percentage",
    ) -> List[str]:
        os.makedirs(output_dir, exist_ok=True)

        video_info = None
        if self.ffmpeg:
            video_info = self.ffmpeg.get_video_info(input_path)

        duration = video_info.duration if video_info else 300.0

        if interval_type == "percentage":
            interval = duration / (count + 1)
        else:
            interval = duration / count

        preview_files = []

        for i in range(1, count + 1):
            timestamp = interval * i
            output_path = os.path.join(output_dir, f"preview_{i:03d}.jpg")

            cmd = [
                "ffmpeg",
                "-ss", str(timestamp),
                "-i", input_path,
                "-vframes", "1",
                "-q:v", "2",
                output_path,
                "-y",
            ]

            import subprocess
            try:
                subprocess.run(cmd, check=True, capture_output=True)
                preview_files.append(output_path)
            except Exception as e:
                logger.warning(f"Failed to generate preview {i}: {e}")

        return preview_files