"""Step 1: Download video from URL using yt-dlp."""

import json
import time
from pathlib import Path

import yt_dlp

from src.config import AppConfig
from src.models import StepResult, VideoMeta
from src.utils.ffmpeg_utils import get_duration, get_video_info
from src.utils.logger import logger


def download_video(url: str, output_dir: Path, config: AppConfig) -> StepResult:
    """Download a video from the given URL.

    Args:
        url: Video URL.
        output_dir: Directory to save the downloaded video.
        config: Application configuration.

    Returns:
        StepResult with output file path in output_files[0].
    """
    start_time = time.time()
    output_path = output_dir / "original.mp4"
    meta_path = output_dir / "video_meta.json"

    ydl_opts = {
        "format": config.download.format,
        "outtmpl": str(output_path),
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [_progress_hook],
    }

    if config.download.proxy:
        ydl_opts["proxy"] = config.download.proxy

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)

            # Save metadata
            meta = VideoMeta(
                title=info.get("title", ""),
                description=info.get("description", ""),
                duration=float(info.get("duration", 0)),
                width=int(info.get("width", 0)),
                height=int(info.get("height", 0)),
                fps=float(info.get("fps", 0)),
                source_url=url,
            )

            # Fallback: get metadata from ffprobe if yt-dlp returned zeros
            if output_path.exists() and (not meta.duration or not meta.width):
                logger.debug("  Enriching metadata from ffprobe...")
                try:
                    probe_info = get_video_info(output_path)
                    probe_duration = get_duration(output_path)
                    if not meta.duration:
                        meta.duration = probe_duration
                    if not meta.width:
                        meta.width = probe_info["width"]
                    if not meta.height:
                        meta.height = probe_info["height"]
                    if not meta.fps:
                        meta.fps = probe_info["fps"]
                except Exception as probe_err:
                    logger.warning(f"  ffprobe fallback failed: {probe_err}")
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta.__dict__, f, ensure_ascii=False, indent=2)

        logger.info(f"Downloaded: {meta.title} ({meta.duration:.0f}s)")

        return StepResult(
            step_name="download",
            success=True,
            output_files=[str(output_path), str(meta_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Download failed: {e}")
        return StepResult(
            step_name="download",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _progress_hook(d: dict) -> None:
    """Log download progress."""
    if d["status"] == "downloading":
        pct = d.get("_percent_str", "?%")
        speed = d.get("_speed_str", "?")
        logger.debug(f"  Downloading: {pct} at {speed}")
    elif d["status"] == "finished":
        logger.info("  Download complete, processing...")
