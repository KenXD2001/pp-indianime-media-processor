import subprocess
import os
import logging
import asyncio
import shutil
import re
from typing import Optional, List, Dict, Any, Callable
from pathlib import Path
from dataclasses import dataclass

from app.ffmpeg.progress import ProgressParser, EncodingProgress

logger = logging.getLogger(__name__)


@dataclass
class VideoInfo:
    width: int
    height: int
    duration: float
    codec: str
    fps: float
    bitrate: int


@dataclass
class ProcessResult:
    success: bool
    output_dir: str
    quality_files: Dict[str, str]
    thumbnail: str
    previews: List[str]
    error: Optional[str] = None


class FFmpegProcessor:
    def __init__(self, settings):
        self.settings = settings
        self.ffmpeg_path = settings.FFMPEG_PATH
        self.ffprobe_path = settings.FFPROBE_PATH
        self._active_encoder = self._detect_active_encoder()

    def _detect_active_encoder(self) -> str:
        """Detect which video encoder actually works on this system.

        Tests each encoder with a real dummy encode (not just listing).
        Returns one of: libx264, h264_nvenc, h264_vaapi, h264_qsv.
        Falls back to libx264 if nothing else works.
        """
        encoders_to_test = [
            ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "fast"]),
            ("h264_vaapi", ["-vaapi_device", "/dev/dri/renderD128",
                            "-vf", "format=nv12,hwupload",
                            "-c:v", "h264_vaapi"]),
            ("h264_qsv", ["-c:v", "h264_qsv", "-preset", "fast"]),
        ]

        for encoder_name, extra_opts in encoders_to_test:
            if self._test_encoder(encoder_name, extra_opts):
                logger.info(f"Using hardware/software encoder: {encoder_name}")
                return encoder_name

        logger.info("Falling back to libx264 (software encoder)")
        return "libx264"

    def _test_encoder(self, encoder_name: str, extra_opts: List[str]) -> bool:
        """Test if an encoder actually works by running a tiny dummy encode."""
        try:
            cmd = [self.ffmpeg_path]
            cmd.extend(extra_opts)
            cmd.extend([
                "-f", "lavfi",
                "-i", "color=c=red:s=64x64:d=0.1",
                "-frames:v", "1",
                "-f", "null",
                "-",
            ])

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=15,
            )

            if result.returncode == 0:
                return True

            logger.debug(f"Encoder {encoder_name} test failed: {result.stderr[:200]}")
            return False

        except (subprocess.TimeoutExpired, FileNotFoundError, Exception) as e:
            logger.debug(f"Encoder {encoder_name} test exception: {e}")
            return False

    def check_ffmpeg(self) -> bool:
        try:
            subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True,
                check=True,
            )
            return True
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.error(f"FFmpeg not available: {e}")
            return False

    def get_video_info(self, input_path: str) -> Optional[VideoInfo]:
        cmd = [
            self.ffprobe_path,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            input_path,
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            import json
            data = json.loads(result.stdout)

            video_stream = next(
                (s for s in data.get("streams", []) if s.get("codec_type") == "video"),
                None
            )
            if not video_stream:
                return None

            duration = float(data.get("format", {}).get("duration", 0))
            bitrate = int(data.get("format", {}).get("bit_rate", 0))

            fps_str = video_stream.get("r_frame_rate", "30/1")
            if "/" in fps_str:
                num, den = fps_str.split("/")
                fps = float(num) / float(den) if float(den) != 0 else 30.0
            else:
                fps = float(fps_str)

            return VideoInfo(
                width=int(video_stream.get("width", 0)),
                height=int(video_stream.get("height", 0)),
                duration=duration,
                codec=video_stream.get("codec_name", "unknown"),
                fps=fps,
                bitrate=bitrate,
            )
        except Exception as e:
            logger.error(f"Failed to get video info: {e}")
            return None

    def _build_encoder_args(self) -> List[str]:
        if self._active_encoder == "h264_nvenc":
            return ["-c:v", "h264_nvenc", "-preset", "hq"]
        elif self._active_encoder == "h264_vaapi":
            return [
                "-vaapi_device", "/dev/dri/renderD128",
                "-vf", "format=nv12,hwupload,scale_vaapi=format=nv12",
                "-c:v", "h264_vaapi",
            ]
        elif self._active_encoder == "h264_qsv":
            return ["-c:v", "h264_qsv", "-preset", "fast"]
        else:
            return ["-c:v", "libx264", "-preset", self.settings.PRESET, "-crf", str(self.settings.CRF)]

    def _run_ffmpeg(self, cmd: List[str], quality_label: str, timeout: int = 3600) -> Optional[str]:
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if result.returncode == 0:
                return None

            error_msg = result.stderr.strip() if result.stderr else "Unknown error"
            error_lines = [l for l in error_msg.split("\n") if l.strip()][-3:]
            logger.error(f"FFmpeg {quality_label} failed: {' | '.join(error_lines)}")
            return f"FFmpeg {quality_label} failed: {' | '.join(error_lines)}"

        except subprocess.TimeoutExpired:
            logger.error(f"FFmpeg {quality_label} timeout")
            return f"FFmpeg {quality_label} timeout"
        except Exception as e:
            logger.error(f"FFmpeg {quality_label} exception: {e}")
            return f"FFmpeg {quality_label} exception: {e}"

    def _run_ffmpeg_with_progress(
        self,
        cmd: List[str],
        quality_label: str,
        total_duration: float,
        timeout: int = 3600,
        progress_threshold: float = 5.0,
    ) -> Optional[str]:
        """Run FFmpeg and stream progress updates to logger.

        Reads stderr line-by-line to extract frame/time/speed info.
        Logs progress every `progress_threshold` percent.
        """
        parser = ProgressParser(total_duration=total_duration)

        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )

            stderr_lines = []

            try:
                for line in process.stderr:
                    stderr_lines.append(line)

                    progress = parser.parse(line)
                    if progress is None:
                        continue

                    if parser.should_log(progress, threshold=progress_threshold):
                        logger.info(f"[PROGRESS] {quality_label}: {progress.percentage:5.1f}% "
                                    f"speed={progress.speed} fps={progress.fps:.1f}")

                process.wait(timeout=timeout)

            except subprocess.TimeoutExpired:
                process.kill()
                logger.error(f"FFmpeg {quality_label} timeout after {timeout}s")
                return f"FFmpeg {quality_label} timeout"

            if process.returncode == 0:
                return None

            full_stderr = "".join(stderr_lines)
            error_lines = [l.strip() for l in full_stderr.split("\n") if l.strip()][-3:]
            logger.error(f"FFmpeg {quality_label} failed: {' | '.join(error_lines)}")
            return f"FFmpeg {quality_label} failed: {' | '.join(error_lines)}"

        except FileNotFoundError:
            logger.error(f"FFmpeg binary not found at {self.ffmpeg_path}")
            return "FFmpeg not found"
        except Exception as e:
            logger.error(f"FFmpeg {quality_label} exception: {e}")
            return f"FFmpeg {quality_label} exception: {e}"

    def _select_tracks(self, cmd: List[str], video_info: VideoInfo) -> List[str]:
        if video_info.codec in ("hevc", "h265"):
            cmd.extend(["-c:v", "copy"])
        return cmd

    def generate_hls(
        self,
        input_path: str,
        output_dir: str,
        qualities: List[str] = None,
    ) -> Dict[str, str]:
        if qualities is None:
            qualities = self.settings.QUALITIES

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        video_info = self.get_video_info(input_path)
        if not video_info:
            raise RuntimeError("Could not get video info")

        output_files = {}
        segment_duration = self.settings.HLS_SEGMENT_DURATION

        logger.info(
            f"Source: {video_info.width}x{video_info.height} {video_info.codec} "
            f"{video_info.duration:.0f}s | Encoder: {self._active_encoder}"
        )

        for quality in qualities:
            quality_dir = output_dir / quality
            quality_dir.mkdir(exist_ok=True)

            height = int(quality)
            width = int(height * 16 / 9)

            if video_info.width > 0 and width > video_info.width:
                width = video_info.width
                height = int(width * 9 / 16)
                if height % 2 != 0:
                    height -= 1

            if width % 2 != 0:
                width -= 1

            output_file = quality_dir / "index.m3u8"

            cmd = [
                self.ffmpeg_path,
                "-hide_banner",
                "-y",
                "-i", str(input_path),
            ]

            if self._active_encoder == "libx264":
                cmd.extend([
                    "-vf", f"scale={width}:{height}",
                    "-c:v", "libx264",
                    "-preset", self.settings.PRESET,
                    "-crf", str(self.settings.CRF),
                ])
            elif self._active_encoder == "h264_nvenc":
                cmd.extend([
                    "-vf", f"scale={width}:{height}",
                    "-c:v", "h264_nvenc",
                    "-preset", "hq",
                ])
            elif self._active_encoder == "h264_vaapi":
                cmd.extend([
                    "-vf", f"scale={width}:{height},format=nv12,hwupload",
                    "-c:v", "h264_vaapi",
                ])
            else:
                cmd.extend([
                    "-vf", f"scale={width}:{height}",
                    "-c:v", self._active_encoder,
                    "-preset", "fast",
                ])

            cmd.extend([
                "-c:a", "aac",
                "-b:a", self.settings.AUDIO_BITRATE,
                "-ac", "2",
                "-ar", "44100",
                "-hls_time", str(segment_duration),
                "-hls_list_size", "0",
                "-hls_playlist_type", "vod",
                "-hls_segment_filename", str(quality_dir / "segment_%03d.ts"),
                str(output_file),
            ])

            logger.info(f"Generating HLS for {quality}p ({width}x{height}) "
                       f"| source duration: {video_info.duration:.0f}s")
            error = self._run_ffmpeg_with_progress(
                cmd,
                f"{quality}p",
                total_duration=video_info.duration,
                timeout=3600,
                progress_threshold=5.0,
            )

            if error is None and output_file.exists():
                output_files[quality] = str(output_file)
                logger.info(f"HLS {quality}p generation complete")
            else:
                logger.error(f"HLS {quality}p generation failed")

        master_playlist = self._create_master_playlist(
            output_dir, qualities, output_files
        )
        output_files["master"] = master_playlist

        return output_files

    def _create_master_playlist(
        self,
        output_dir: Path,
        qualities: List[str],
        output_files: Dict[str, str],
    ) -> str:
        master_path = output_dir / "master.m3u8"
        available = [q for q in qualities if q in output_files]

        with open(master_path, "w") as f:
            f.write("#EXTM3U\n")
            f.write("#EXT-X-VERSION:3\n\n")

            for quality in sorted(available, key=lambda x: int(x)):
                try:
                    height = int(quality)
                except ValueError:
                    continue

                if height not in (360, 480, 720, 1080):
                    continue

                bandwidth = self._estimate_bandwidth(height)
                width = int(height * 16 / 9)

                if width % 2 != 0:
                    width -= 1

                f.write(
                    f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth},RESOLUTION={width}x{height}\n"
                )
                f.write(f"{quality}/index.m3u8\n\n")

        return str(master_path)

    @staticmethod
    def _estimate_bandwidth(height: int) -> int:
        bandwidth_map = {
            360: 800000,
            480: 1400000,
            720: 2800000,
            1080: 5000000,
        }
        return bandwidth_map.get(height, 1000000)

    def generate_thumbnail(
        self,
        input_path: str,
        output_path: str,
        timestamp: str = "00:00:05",
        quality: int = 2,
    ) -> str:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            self.ffmpeg_path,
            "-hide_banner",
            "-y",
            "-ss", timestamp,
            "-i", str(input_path),
            "-vframes", "1",
            "-q:v", str(quality),
            str(output_path),
        ]

        error = self._run_ffmpeg(cmd, "thumbnail", timeout=60)
        if error is not None or not output_path.exists():
            logger.warning(f"Thumbnail generation failed, trying alternate timestamp")
            cmd = [self.ffmpeg_path, "-hide_banner", "-y",
                   "-i", str(input_path), "-vframes", "1",
                   "-q:v", str(quality), str(output_path)]
            self._run_ffmpeg(cmd, "thumbnail (fallback)", timeout=60)

        return str(output_path)

    def generate_previews(
        self,
        input_path: str,
        output_dir: str,
        count: int = None,
        interval_type: str = "percentage",
    ) -> List[str]:
        if count is None:
            count = self.settings.PREVIEW_COUNT

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        video_info = self.get_video_info(input_path)
        if not video_info or video_info.duration <= 0:
            logger.warning("Cannot determine video duration, skipping previews")
            return []

        duration = video_info.duration
        if interval_type == "percentage":
            interval = duration / (count + 1)
        else:
            interval = duration / count

        preview_files = []

        for i in range(1, count + 1):
            timestamp = interval * i
            output_path = output_dir / f"preview_{i:03d}.jpg"

            cmd = [
                self.ffmpeg_path,
                "-hide_banner",
                "-y",
                "-ss", f"{timestamp:.2f}",
                "-i", str(input_path),
                "-vframes", "1",
                "-q:v", "2",
                "-vf", "scale=320:-1",
                str(output_path),
            ]

            error = self._run_ffmpeg(cmd, f"preview {i}", timeout=30)
            if error is None and output_path.exists():
                preview_files.append(str(output_path))

        logger.info(f"Generated {len(preview_files)}/{count} previews")
        return preview_files

    async def generate_hls_async(
        self, *args, **kwargs
    ) -> Dict[str, str]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.generate_hls, *args, **kwargs
        )

    async def generate_thumbnail_async(
        self, *args, **kwargs
    ) -> str:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.generate_thumbnail, *args, **kwargs
        )

    async def generate_previews_async(
        self, *args, **kwargs
    ) -> List[str]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.generate_previews, *args, **kwargs
        )


def get_ffmpeg_processor(settings) -> FFmpegProcessor:
    return FFmpegProcessor(settings)