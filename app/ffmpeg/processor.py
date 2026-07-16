import subprocess
import os
import logging
from typing import Optional
from ..config import settings

logger = logging.getLogger(__name__)


class FFmpegProcessor:
    def __init__(self):
        self.ffmpeg_path = settings.FFMPEG_PATH
        self.ffprobe_path = settings.FFPROBE_PATH

    def check_ffmpeg(self) -> bool:
        try:
            subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True,
                check=True,
            )
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    def get_video_info(self, input_path: str) -> dict:
        cmd = [
            self.ffprobe_path,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            input_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        import json
        return json.loads(result.stdout)

    def generate_hls(
        self,
        input_path: str,
        output_dir: str,
        qualities: list[str] = ["360", "480", "720", "1080"],
    ) -> dict[str, str]:
        os.makedirs(output_dir, exist_ok=True)

        output_files = {}

        for quality in qualities:
            quality_dir = os.path.join(output_dir, quality)
            os.makedirs(quality_dir, exist_ok=True)

            height = int(quality)
            width = int(height * 16 / 9)

            output_file = os.path.join(quality_dir, "index.m3u8")

            cmd = [
                self.ffmpeg_path,
                "-i", input_path,
                "-vf", f"scale={width}:{height}",
                "-c:v", "libx264",
                "-preset", "fast",
                "-c:a", "aac",
                "-b:a", "128k",
                "-hls_time", "10",
                "-hls_list_size", "0",
                "-hls_segment_filename", os.path.join(quality_dir, "segment_%03d.ts"),
                output_file,
                "-y",
            ]

            logger.info(f"Generating HLS for quality {quality}p")
            subprocess.run(cmd, check=True, capture_output=True)
            output_files[quality] = output_file

        master_playlist = os.path.join(output_dir, "master.m3u8")
        self._create_master_playlist(output_dir, qualities, master_playlist)
        output_files["master"] = master_playlist

        return output_files

    def _create_master_playlist(
        self, output_dir: str, qualities: list[str], master_path: str
    ):
        with open(master_path, "w") as f:
            f.write("#EXTM3U\n")
            f.write("#EXT-X-VERSION:3\n\n")

            for quality in sorted(qualities, key=int):
                height = int(quality)
                bandwidth = self._estimate_bandwidth(height)
                f.write(
                    f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth},RESOLUTION={int(height * 16 / 9)}x{height}\n"
                )
                f.write(f"{quality}/index.m3u8\n\n")

    def _estimate_bandwidth(self, height: int) -> int:
        bandwidth_map = {
            360: 800000,
            480: 1400000,
            720: 2800000,
            1080: 5000000,
        }
        return bandwidth_map.get(height, 1000000)

    def generate_thumbnail(
        self, input_path: str, output_path: str, timestamp: str = "00:00:10"
    ) -> str:
        cmd = [
            self.ffmpeg_path,
            "-i", input_path,
            "-ss", timestamp,
            "-vframes", "1",
            "-q:v", "2",
            output_path,
            "-y",
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return output_path

    def generate_previews(
        self, input_path: str, output_dir: str, count: int = 5
    ) -> list[str]:
        os.makedirs(output_dir, exist_ok=True)

        video_info = self.get_video_info(input_path)
        duration = float(video_info["format"]["duration"])

        interval = duration / (count + 1)
        preview_files = []

        for i in range(1, count + 1):
            timestamp = interval * i
            output_path = os.path.join(output_dir, f"preview_{i:03d}.jpg")

            cmd = [
                self.ffmpeg_path,
                "-i", input_path,
                "-ss", str(timestamp),
                "-vframes", "1",
                "-q:v", "2",
                output_path,
                "-y",
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            preview_files.append(output_path)

        return preview_files


ffmpeg_processor = FFmpegProcessor()
