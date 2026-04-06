"""In-memory metrics collector for pipeline job tracking."""

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from src.models import StepResult
from src.utils.logger import logger


@dataclass
class LLMCallMetric:
    """Metrics for a single LLM API call."""
    step: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    purpose: str = ""


@dataclass
class StepMetric:
    """Metrics for a single pipeline step."""
    name: str
    duration_seconds: float = 0.0
    success: bool = True
    error: str | None = None
    details: dict = field(default_factory=dict)


class JobMetrics:
    """Collects metrics for a single pipeline job run."""

    def __init__(self, job_id: str, source_url: str = ""):
        self.job_id = job_id
        self.source_url = source_url
        self.video_duration_seconds: float = 0.0
        self.video_resolution: str = ""
        self.steps: list[StepMetric] = []
        self.llm_calls: list[LLMCallMetric] = []
        self.success: bool = False
        self.created_at: str = datetime.now(timezone.utc).isoformat()
        self.completed_at: str = ""
        self._start_time: float = time.time()

    def set_video_info(self, duration: float, width: int, height: int) -> None:
        """Set video metadata for this job."""
        self.video_duration_seconds = duration
        self.video_resolution = f"{width}x{height}" if width and height else ""

    def record_step(self, result: StepResult, details: dict | None = None) -> None:
        """Record a completed step."""
        self.steps.append(StepMetric(
            name=result.step_name,
            duration_seconds=result.duration_seconds,
            success=result.success,
            error=result.error,
            details=details or {},
        ))

    def record_llm_call(
        self,
        step: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        purpose: str = "",
    ) -> None:
        """Record a single LLM API call."""
        self.llm_calls.append(LLMCallMetric(
            step=step,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost_usd,
            purpose=purpose,
        ))

    def finalize(self, success: bool) -> None:
        """Mark job as complete."""
        self.success = success
        self.completed_at = datetime.now(timezone.utc).isoformat()

    @property
    def total_duration_seconds(self) -> float:
        return time.time() - self._start_time

    @property
    def total_tokens(self) -> int:
        return sum(c.prompt_tokens + c.completion_tokens for c in self.llm_calls)

    @property
    def total_prompt_tokens(self) -> int:
        return sum(c.prompt_tokens for c in self.llm_calls)

    @property
    def total_completion_tokens(self) -> int:
        return sum(c.completion_tokens for c in self.llm_calls)

    @property
    def total_cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.llm_calls)

    def to_dict(self) -> dict:
        """Serialize to dict for JSON export."""
        return {
            "job_id": self.job_id,
            "source_url": self.source_url,
            "video_duration_seconds": self.video_duration_seconds,
            "video_resolution": self.video_resolution,
            "total_duration_seconds": round(self.total_duration_seconds, 2),
            "success": self.success,
            "steps": [
                {
                    "name": s.name,
                    "duration_seconds": round(s.duration_seconds, 2),
                    "success": s.success,
                    "error": s.error,
                    "details": s.details,
                }
                for s in self.steps
            ],
            "llm_usage": {
                "total_tokens": self.total_tokens,
                "prompt_tokens": self.total_prompt_tokens,
                "completion_tokens": self.total_completion_tokens,
                "total_cost_usd": round(self.total_cost_usd, 6),
                "calls": [
                    {
                        "step": c.step,
                        "model": c.model,
                        "prompt_tokens": c.prompt_tokens,
                        "completion_tokens": c.completion_tokens,
                        "cost_usd": round(c.cost_usd, 6),
                        "purpose": c.purpose,
                    }
                    for c in self.llm_calls
                ],
            },
            "created_at": self.created_at,
            "completed_at": self.completed_at,
        }

    def save_json(self, path: Path) -> None:
        """Save metrics to JSON file."""
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.debug(f"  Failed to save metrics.json: {e}")
