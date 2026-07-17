import re
import logging
import time
from typing import Optional, Callable
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class EncodingProgress:
    percentage: float = 0.0
    current_time: float = 0.0
    total_time: float = 0.0
    speed: str = "0x"
    fps: float = 0.0
    bitrate: str = "N/A"
    frame: int = 0
    elapsed_real: float = 0.0


class ProgressParser:
    """Parses FFmpeg stderr progress output in real-time.

    FFmpeg outputs lines like:
        frame=  120 fps=24 q=28.0 size=    1024kB time=00:00:05.00 bitrate=... speed=1.5x
        frame=  240 fps=24 q=28.0 size=    2048kB time=00:00:10.00 bitrate=... speed=1.5x

    Extracts time, speed, fps and calculates percentage based on duration.
    """

    PROGRESS_RE = re.compile(
        r"frame=\s*(?P<frame>\d+).*?"
        r"time=(?P<time>\d{2}:\d{2}:\d{2}\.\d{2}).*?"
        r"speed=\s*(?P<speed>[\d.]+)x"
        r"(?:.*?fps=\s*(?P<fps>[\d.]+))?"
        r"(?:.*?bitrate=\s*(?P<bitrate>[\d.]+\s*\w+/s))?"
    )

    def __init__(self, total_duration: float, on_progress: Optional[Callable] = None):
        self.total_duration = total_duration
        self.on_progress = on_progress
        self.last_log_percent = -10
        self.start_time = time.time()

    def parse(self, line: str) -> Optional[EncodingProgress]:
        if "time=" not in line or "frame=" not in line:
            return None

        match = self.PROGRESS_RE.search(line)
        if not match:
            return None

        try:
            time_str = match.group("time")
            parts = time_str.split(":")
            if len(parts) != 3:
                return None

            hours, minutes, seconds = parts
            current_time = (
                int(hours) * 3600
                + int(minutes) * 60
                + float(seconds)
            )

            frame = int(match.group("frame"))
            speed_str = match.group("speed")
            fps_str = match.group("fps") or "0"
            bitrate_str = match.group("bitrate") or "N/A"

            percentage = 0.0
            if self.total_duration > 0:
                percentage = min(100.0, (current_time / self.total_duration) * 100)

            return EncodingProgress(
                percentage=percentage,
                current_time=current_time,
                total_time=self.total_duration,
                speed=speed_str + "x",
                fps=float(fps_str),
                bitrate=bitrate_str,
                frame=frame,
                elapsed_real=time.time() - self.start_time,
            )

        except (ValueError, AttributeError):
            return None

    def format_progress_bar(
        self,
        progress: EncodingProgress,
        quality: str,
        bar_width: int = 30,
    ) -> str:
        filled = int(bar_width * progress.percentage / 100)
        bar = "█" * filled + "░" * (bar_width - filled)

        current_str = self._format_time(progress.current_time)
        total_str = self._format_time(progress.total_time)

        return (
            f"[{quality}p] [{bar}] {progress.percentage:5.1f}% "
            f"({current_str}/{total_str}) "
            f"speed={progress.speed} fps={progress.fps:.1f} "
            f"frame={progress.frame}"
        )

    @staticmethod
    def _format_time(seconds: float) -> str:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        if hours > 0:
            return f"{hours:d}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"

    def should_log(self, progress: EncodingProgress, threshold: float = 5.0) -> bool:
        if progress.percentage - self.last_log_percent >= threshold:
            self.last_log_percent = progress.percentage
            return True
        return False

    def on_line(self, line: str, quality: str) -> Optional[EncodingProgress]:
        progress = self.parse(line)
        if progress is None:
            return None

        if self.on_progress:
            try:
                self.on_progress(progress, quality, line)
            except Exception as e:
                logger.debug(f"Progress callback error: {e}")

        return progress