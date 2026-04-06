"""File and directory utilities."""

import re
import shutil
import uuid
from pathlib import Path


def create_job_dir(base_dir: Path) -> tuple[str, Path]:
    """Create a unique job directory under base_dir. Returns (job_id, job_path)."""
    job_id = uuid.uuid4().hex[:8]
    job_path = base_dir / job_id
    job_path.mkdir(parents=True, exist_ok=True)
    return job_id, job_path


def cleanup_job_dir(job_path: Path) -> None:
    """Remove a job directory and all its contents."""
    if job_path.exists():
        shutil.rmtree(job_path)


def sanitize_filename(name: str, max_length: int = 100) -> str:
    """Sanitize a string for use as a filename."""
    name = re.sub(r'[<>:"/\\|?*]', "", name)
    name = re.sub(r"\s+", "_", name.strip())
    return name[:max_length] if name else "untitled"


def ensure_dir(path: Path) -> Path:
    """Ensure a directory exists and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path
