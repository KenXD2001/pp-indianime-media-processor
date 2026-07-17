import asyncio
import logging
import os
from typing import List, Optional

from app.ffmpeg.processor import FFmpegProcessor
from app.config import settings

logger = logging.getLogger(__name__)


class HLSProcessor:
    def __init__(self, ffmpeg_processor: FFmpegProcessor = None):
        self.ffmpeg = ffmpeg_processor

    async def generate_master_playlist(
        self,
        output_dir: str,
        qualities: List[str],
        video_info: dict,
    ) -> str:
        master_path = os.path.join(output_dir, "master.m3u8")

        with open(master_path, "w") as f:
            f.write("#EXTM3U\n")
            f.write("#EXT-X-VERSION:3\n\n")

            for quality in sorted(qualities, key=lambda x: int(x)):
                height = int(quality)
                bandwidth = self._estimate_bandwidth(height)
                width = int(height * 16 / 9)

                f.write(
                    f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth},RESOLUTION={width}x{height}\n"
                )
                f.write(f"{quality}/index.m3u8\n\n")

        return master_path

    @staticmethod
    def _estimate_bandwidth(height: int) -> int:
        bandwidth_map = {
            360: 800000,
            480: 1400000,
            720: 2800000,
            1080: 5000000,
        }
        return bandwidth_map.get(height, 1000000)

    def get_segment_duration(self) -> int:
        return settings.HLS_SEGMENT_DURATION

    def get_playlist_type(self) -> str:
        return "vod"