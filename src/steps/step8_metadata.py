"""Step 8: Generate and embed metadata into the final video."""

import json
import time
from pathlib import Path

from src.config import AppConfig
from src.models import StepResult, VideoMeta
from src.utils.ffmpeg_utils import run_ffmpeg
from src.utils.file_utils import sanitize_filename
from src.utils.llm_client import llm_completion
from src.utils.logger import logger


def generate_metadata(
    video_path: Path,
    meta_path: Path,
    output_dir: Path,
    final_output_dir: Path,
    config: AppConfig,
) -> StepResult:
    """Translate metadata and embed into the final video.

    Args:
        video_path: Path to the final composed video.
        meta_path: Path to the original video_meta.json.
        output_dir: Job temp directory.
        final_output_dir: Final output directory (e.g., output/).
        config: Application configuration.

    Returns:
        StepResult with output_files = [output/{title}.mp4].
    """
    start_time = time.time()

    try:
        # Load original metadata
        with open(meta_path, encoding="utf-8") as f:
            meta_dict = json.load(f)
        meta = VideoMeta(**meta_dict)

        # Translate title and description
        vi_title, vi_description = _translate_metadata(meta, config)

        # Generate output filename
        filename = sanitize_filename(vi_title) + ".mp4"
        final_path = final_output_dir / filename

        # Embed metadata using ffmpeg
        run_ffmpeg(
            [
                "-i", str(video_path),
                "-metadata", f"title={vi_title}",
                "-metadata", f"description={vi_description}",
                "-metadata", f"comment=Dubbed from: {meta.source_url}",
                "-metadata", "language=vie",
                "-c", "copy",
                str(final_path),
            ],
            desc="Embed metadata",
        )

        logger.info(f"  Final output: {final_path}")

        return StepResult(
            step_name="metadata",
            success=True,
            output_files=[str(final_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Metadata generation failed: {e}")
        return StepResult(
            step_name="metadata",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _translate_metadata(meta: VideoMeta, config: AppConfig) -> tuple[str, str]:
    """Translate title and description from Chinese to Vietnamese using LiteLLM."""
    prompt = (
        f"Dịch tiêu đề và mô tả video sau sang tiếng Việt tự nhiên.\n\n"
        f"Tiêu đề: {meta.title}\n"
        f"Mô tả: {meta.description[:500]}\n\n"
        f"Trả về đúng 2 dòng:\n"
        f"Dòng 1: Tiêu đề tiếng Việt\n"
        f"Dòng 2: Mô tả tiếng Việt"
    )

    try:
        response = llm_completion(
            messages=[
                {"role": "system", "content": "Bạn là dịch giả Trung-Việt chuyên nghiệp."},
                {"role": "user", "content": prompt},
            ],
            config=config,
            model_override=config.translation.model,
            purpose="translate_metadata",
        )

        result = response.choices[0].message.content.strip()
        lines = result.split("\n", 1)
        vi_title = lines[0].strip() if lines else meta.title
        vi_description = lines[1].strip() if len(lines) > 1 else meta.description

        return vi_title, vi_description

    except Exception as e:
        logger.warning(f"  Metadata translation failed: {e}. Using original.")
        return meta.title, meta.description
