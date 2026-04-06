"""Step 2: Extract audio and video-only streams using ffmpeg."""

import time
from pathlib import Path

from src.config import AppConfig
from src.models import StepResult
from src.utils.ffmpeg_utils import get_duration, run_ffmpeg
from src.utils.logger import logger


def extract_audio_and_video(video_path: Path, output_dir: Path, config: AppConfig | None = None) -> StepResult:
    """Separate audio (WAV 16kHz mono) and video-only from source video.

    Args:
        video_path: Path to the source video.
        output_dir: Directory to save output files.
        config: Application configuration (optional, for trim support).

    Returns:
        StepResult with output_files = [audio.wav, video_only.mp4].
    """
    start_time = time.time()
    audio_path = output_dir / "audio.wav"
    video_only_path = output_dir / "video_only.mp4"

    try:
        # Calculate trim parameters
        trim_args = _build_trim_args(video_path, config)

        # Extract audio: WAV 16kHz mono (optimal for Whisper)
        run_ffmpeg(
            trim_args + [
                "-i", str(video_path),
                "-vn",
                "-acodec", "pcm_s16le",
                "-ar", "16000",
                "-ac", "1",
                str(audio_path),
            ],
            desc="Extract audio",
        )
        logger.debug(f"  Audio extracted: {audio_path.name}")

        # Extract video-only (copy stream, no re-encode)
        run_ffmpeg(
            trim_args + [
                "-i", str(video_path),
                "-an",
                "-c:v", "copy",
                str(video_only_path),
            ],
            desc="Extract video-only",
        )
        logger.debug(f"  Video-only extracted: {video_only_path.name}")

        # Validate durations match
        audio_dur = get_duration(audio_path)
        video_dur = get_duration(video_only_path)
        if abs(audio_dur - video_dur) > 1.0:
            logger.warning(
                f"  Duration mismatch: audio={audio_dur:.1f}s, video={video_dur:.1f}s"
            )

        return StepResult(
            step_name="extract",
            success=True,
            output_files=[str(audio_path), str(video_only_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Extraction failed: {e}")
        return StepResult(
            step_name="extract",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _build_trim_args(video_path: Path, config: AppConfig | None) -> list[str]:
    """Build ffmpeg trim arguments (-ss and -t) from transform config."""
    if config is None:
        return []

    t = config.transform
    if t.trim_in <= 0 and t.trim_out <= 0:
        return []

    args = []
    if t.trim_in > 0:
        args += ["-ss", f"{t.trim_in:.3f}"]
        logger.info(f"  Trim: cutting {t.trim_in:.1f}s from start")

    if t.trim_out > 0:
        total_dur = get_duration(video_path)
        usable_dur = total_dur - t.trim_in - t.trim_out
        if usable_dur <= 0:
            raise ValueError(
                f"Trim values too large: trim_in={t.trim_in}s + trim_out={t.trim_out}s "
                f">= video duration {total_dur:.1f}s"
            )
        args += ["-t", f"{usable_dur:.3f}"]
        logger.info(f"  Trim: cutting {t.trim_out:.1f}s from end (usable: {usable_dur:.1f}s)")

    return args
