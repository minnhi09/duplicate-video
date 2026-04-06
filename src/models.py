"""Data models for the video dub pipeline."""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Segment:
    """A transcript segment with timestamp."""
    index: int
    start: float  # seconds
    end: float    # seconds
    text: str

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class VideoMeta:
    """Metadata of a video."""
    title: str = ""
    description: str = ""
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    source_url: str = ""


@dataclass
class StepResult:
    """Result of a pipeline step."""
    step_name: str
    success: bool
    output_files: list[str] = field(default_factory=list)
    duration_seconds: float = 0.0
    error: str | None = None


@dataclass
class PipelineState:
    """Checkpoint state for the pipeline."""
    job_id: str
    source_url: str
    completed_steps: list[str] = field(default_factory=list)
    current_step: str | None = None
    video_meta: VideoMeta | None = None
    files: dict[str, str] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""
