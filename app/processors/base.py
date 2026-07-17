import os
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    success: bool
    output_files: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    metrics: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProcessingContext:
    job_id: str
    episode_id: str
    video_url: str
    temp_dir: Path
    input_file: Path
    output_dir: Path

    quality_files: Dict[str, Path] = field(default_factory=dict)
    thumbnail_file: Optional[Path] = None
    preview_files: list[Path] = field(default_factory=list)


class BaseProcessor(ABC):
    def __init__(self, ffmpeg_path: str = "ffmpeg", ffprobe_path: str = "ffprobe"):
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path

    @abstractmethod
    async def process(self, context: ProcessingContext) -> ProcessingResult:
        pass

    def get_output_dir(self, context: ProcessingContext, quality: str) -> Path:
        return context.output_dir / quality

    async def build_command(self, context: ProcessingContext, **kwargs) -> list[str]:
        cmd = [self.ffmpeg_path, "-i", str(context.input_file)]
        return cmd

    def get_encoding_preset(self) -> str:
        return "fast"

    def get_video_codec(self) -> str:
        return "libx264"

    def get_audio_codec(self) -> str:
        return "aac"

    async def cleanup(self, context: ProcessingContext):
        for quality_path in context.quality_files.values():
            if quality_path.exists():
                quality_path.unlink()

        if context.thumbnail_file and context.thumbnail_file.exists():
            context.thumbnail_file.unlink()

        for preview_path in context.preview_files:
            if preview_path.exists():
                preview_path.unlink()