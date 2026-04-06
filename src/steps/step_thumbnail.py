"""Step: Generate thumbnail from the best video frame."""

import json
import time
from pathlib import Path

from src.config import AppConfig
from src.models import StepResult, VideoMeta
from src.utils.file_utils import sanitize_filename
from src.utils.logger import logger
from src.utils.thumbnail_utils import (
    PLATFORM_SIZES,
    apply_branding,
    resize_for_platform,
    select_best_frame,
)


def generate_thumbnail(
    video_path: Path,
    meta_path: Path,
    output_dir: Path,
    final_output_dir: Path,
    config: AppConfig,
    custom_title: str | None = None,
) -> StepResult:
    """Generate thumbnail(s) from the final video.

    Flow: select best frame → apply branding → resize for each platform.

    Args:
        video_path: Path to the final composed video.
        meta_path: Path to video_meta.json.
        output_dir: Job temp directory (for intermediate files).
        final_output_dir: Final output directory (e.g., output/).
        config: Application configuration.
        custom_title: Override title text on thumbnail.

    Returns:
        StepResult with output_files = list of thumbnail paths.
    """
    start_time = time.time()

    try:
        if not config.thumbnail.enabled:
            logger.info("  Thumbnail generation disabled, skipping.")
            return StepResult(
                step_name="thumbnail",
                success=True,
                duration_seconds=time.time() - start_time,
            )

        # Load metadata for title
        title = custom_title or ""
        if not title and meta_path.exists():
            title = _get_translated_title(meta_path, final_output_dir)

        tc = config.thumbnail

        # Step 1: Select best frame
        logger.info("  Selecting best thumbnail frame...")
        frame_path, ts = select_best_frame(
            video_path, sample_count=tc.sample_count, work_dir=output_dir
        )

        # Step 2: Apply branding
        branded_path = output_dir / "thumb_branded.jpg"
        logo_path = Path(config.watermark.logo_path) if tc.logo_overlay else None
        apply_branding(
            frame_path=frame_path,
            output_path=branded_path,
            title=title,
            logo_path=logo_path,
            gradient=tc.gradient_overlay,
            text_overlay=tc.text_overlay,
            logo_overlay=tc.logo_overlay,
        )

        # Step 3: Resize for each platform
        base_name = sanitize_filename(title) if title else "video"
        output_files: list[str] = []

        platforms = tc.platforms or ["landscape"]
        for platform in platforms:
            if platform not in PLATFORM_SIZES:
                logger.warning(f"  Unknown thumbnail platform: {platform}, skipping")
                continue

            thumb_name = f"{base_name}_thumb_{platform}.jpg"
            thumb_path = final_output_dir / thumb_name
            resize_for_platform(
                branded_path, thumb_path,
                platform=platform, quality=tc.quality,
            )
            output_files.append(str(thumb_path))
            logger.info(f"  Thumbnail saved: {thumb_path.name}")

        return StepResult(
            step_name="thumbnail",
            success=True,
            output_files=output_files,
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Thumbnail generation failed: {e}")
        return StepResult(
            step_name="thumbnail",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _get_translated_title(meta_path: Path, output_dir: Path) -> str:
    """Get translated title from output video filename or meta."""
    # Try to find the translated video in output dir
    mp4_files = list(output_dir.glob("*.mp4"))
    if mp4_files:
        return mp4_files[0].stem  # filename without extension

    # Fallback to original meta title
    try:
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
        return meta.get("title", "video")
    except Exception:
        return "video"
