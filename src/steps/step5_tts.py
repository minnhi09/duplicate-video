"""Step 5: Text-to-Speech using Edge-TTS."""

import asyncio
import statistics
import time
from pathlib import Path

import edge_tts

from src.config import AppConfig
from src.models import Segment, StepResult
from src.utils.ffmpeg_utils import get_duration, run_ffmpeg
from src.utils.logger import logger
from src.utils.srt_utils import parse_srt


def _parse_subtitle(path: Path) -> list[Segment]:
    """Parse subtitle file (ASS or SRT) into Segment list."""
    if path.suffix.lower() == ".ass":
        from src.utils.ass_utils import parse_ass
        return parse_ass(path)
    return parse_srt(path)


def generate_voiceover(
    srt_path: Path, output_dir: Path, config: AppConfig
) -> StepResult:
    """Generate Vietnamese voiceover from translated SRT.

    Args:
        srt_path: Path to the Vietnamese SRT file.
        output_dir: Directory to save the voiceover audio.
        config: Application configuration.

    Returns:
        StepResult with output_files = [voiceover_vi.wav].
    """
    start_time = time.time()
    output_path = output_dir / "voiceover_vi.wav"

    try:
        segments = _parse_subtitle(srt_path)
        if not segments:
            logger.warning("  Empty transcript, generating silence.")
            # Generate a short silence file
            run_ffmpeg(
                ["-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                 "-t", "1", str(output_path)],
                desc="Generate silence",
            )
            return StepResult(
                step_name="tts",
                success=True,
                output_files=[str(output_path)],
                duration_seconds=time.time() - start_time,
            )

        # Generate TTS clips
        clips_dir = output_dir / "tts_clips"
        clips_dir.mkdir(exist_ok=True)

        asyncio.run(_generate_clips(segments, clips_dir, config))

        # Adjust clip durations and compose final audio
        _compose_audio(segments, clips_dir, output_path, config)

        logger.info(f"  Voiceover generated: {output_path.name}")

        return StepResult(
            step_name="tts",
            success=True,
            output_files=[str(output_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"TTS generation failed: {e}")
        return StepResult(
            step_name="tts",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


async def _generate_clips(
    segments: list[Segment], clips_dir: Path, config: AppConfig
) -> None:
    """Generate TTS audio clips for each segment."""
    for seg in segments:
        clip_path = clips_dir / f"clip_{seg.index:04d}.mp3"
        if clip_path.exists():
            continue

        rate = config.tts.rate
        if config.tts.adaptive_rate:
            rate = _estimate_tts_rate(seg, config)

        communicate = edge_tts.Communicate(
            seg.text,
            voice=config.tts.voice,
            rate=rate,
            pitch=config.tts.pitch,
            volume=config.tts.volume,
        )
        await communicate.save(str(clip_path))
        logger.debug(f"  TTS clip {seg.index} (rate={rate}): {seg.text[:30]}...")


def _estimate_tts_rate(seg: Segment, config: AppConfig) -> str:
    """Estimate Edge-TTS rate to fit segment duration.

    Vietnamese TTS speaks ~4.5 syllables/sec at normal rate.
    Vietnamese words are roughly 1 syllable each (space-separated).
    """
    target_duration = seg.duration
    word_count = len(seg.text.split())

    if word_count <= 0 or target_duration <= 0:
        return config.tts.rate

    estimated_natural_duration = word_count / 4.5
    ratio = estimated_natural_duration / target_duration

    if ratio <= 1.05:
        return config.tts.rate

    boost_pct = int((ratio - 1.0) * 100)
    max_boost = int(config.tts.max_tts_rate_boost.replace("+", "").replace("%", ""))
    boost_pct = min(boost_pct, max_boost)

    return f"+{boost_pct}%"


def _compose_audio(
    segments: list[Segment],
    clips_dir: Path,
    output_path: Path,
    config: AppConfig,
) -> None:
    """Compose all TTS clips into a single audio file, synced to timestamps.

    Supports two modes via config.tts.speed_mode:
    - "uniform": Two-pass approach — compute median speed ratio, apply uniformly (±tolerance)
    - "adaptive": Legacy per-segment independent speed adjustment
    """
    total_duration = max(seg.end for seg in segments) + 0.5

    if config.tts.speed_mode == "uniform":
        _compose_uniform(segments, clips_dir, output_path, total_duration, config)
    else:
        _compose_adaptive(segments, clips_dir, output_path, total_duration, config)


def _compose_uniform(
    segments: list[Segment],
    clips_dir: Path,
    output_path: Path,
    total_duration: float,
    config: AppConfig,
) -> None:
    """Two-pass uniform speed composition for consistent speech rate."""
    tolerance = config.tts.speed_tolerance
    max_overlap = config.tts.max_overlap_seconds

    # --- Pass 1: Collect all speed ratios ---
    clip_info: list[dict] = []
    for i, seg in enumerate(segments):
        clip_path = clips_dir / f"clip_{seg.index:04d}.mp3"
        if not clip_path.exists():
            continue

        actual_duration = get_duration(clip_path)
        target_duration = seg.duration

        # Anti-overlap: limit target to available time before next segment
        if config.tts.overlap_protection and i + 1 < len(segments):
            available_duration = segments[i + 1].start - seg.start
            target_duration = min(target_duration, available_duration)

        ratio = actual_duration / target_duration if target_duration > 0 else 1.0

        clip_info.append({
            "segment": seg,
            "clip_path": clip_path,
            "actual_duration": actual_duration,
            "target_duration": target_duration,
            "raw_ratio": ratio,
            "index_in_list": i,
        })

    if not clip_info:
        _merge_clips_with_timeline([], total_duration, output_path)
        return

    # Compute median speed as the global base speed
    all_ratios = [c["raw_ratio"] for c in clip_info]
    global_speed = statistics.median(all_ratios)
    global_speed = max(global_speed, config.tts.min_speed_factor)
    global_speed = min(global_speed, config.tts.max_speed_factor)

    speed_min = global_speed * (1.0 - tolerance)
    speed_max = global_speed * (1.0 + tolerance)

    logger.debug(f"  [Uniform TTS] Global speed: {global_speed:.3f}x "
                f"(median of {len(all_ratios)} segments, range: "
                f"{min(all_ratios):.3f}-{max(all_ratios):.3f})")
    logger.debug(f"  [Uniform TTS] Allowed range: {speed_min:.3f}x - {speed_max:.3f}x")

    # --- Pass 2: Apply clamped speed to all clips ---
    adjusted_clips: list[tuple[float, Path]] = []
    stats = {"ok": 0, "trimmed": 0, "overlap": 0}
    speed_values: list[float] = []

    for info in clip_info:
        seg = info["segment"]
        clip_path = info["clip_path"]
        raw_ratio = info["raw_ratio"]
        target_duration = info["target_duration"]

        # Clamp speed to ±tolerance around median
        effective_speed = max(speed_min, min(raw_ratio, speed_max))
        # Also clamp to absolute limits
        effective_speed = max(config.tts.min_speed_factor, min(effective_speed, config.tts.max_speed_factor))

        speed_values.append(effective_speed)
        adjusted_path = clips_dir / f"adjusted_{seg.index:04d}.wav"

        if abs(effective_speed - 1.0) < 0.05:
            # Close enough to 1.0 — no speed change needed
            run_ffmpeg(
                ["-i", str(clip_path), "-ar", "16000", "-ac", "1", str(adjusted_path)],
                desc=f"Convert clip {seg.index}",
            )
        else:
            _adjust_speed(clip_path, adjusted_path, effective_speed)

        # Check if adjusted clip fits in the time slot (with overlap allowance)
        adjusted_dur = get_duration(adjusted_path)
        max_allowed = target_duration + max_overlap
        status = "ok"

        if adjusted_dur > max_allowed:
            # Trim with fadeout
            _trim_with_fadeout(adjusted_path, max_allowed)
            status = "trimmed"
            stats["trimmed"] += 1
        elif adjusted_dur > target_duration:
            status = "overlap"
            stats["overlap"] += 1
        else:
            stats["ok"] += 1

        logger.debug(
            f"  [TTS] Seg {seg.index}: raw_ratio={raw_ratio:.3f}, "
            f"effective={effective_speed:.3f}, "
            f"dur={adjusted_dur:.2f}s/{target_duration:.2f}s, "
            f"status={status}"
        )

        adjusted_clips.append((seg.start, adjusted_path))

    # --- Summary log ---
    logger.info(
        f"  [TTS] {stats['ok']} ok, "
        f"{stats['overlap']} overlap, "
        f"{stats['trimmed']} trimmed"
    )
    if speed_values:
        logger.debug(
            f"  [Uniform TTS] Effective speed: "
            f"min={min(speed_values):.3f}, max={max(speed_values):.3f}, "
            f"avg={statistics.mean(speed_values):.3f}"
        )

    _merge_clips_with_timeline(adjusted_clips, total_duration, output_path)


def _compose_adaptive(
    segments: list[Segment],
    clips_dir: Path,
    output_path: Path,
    total_duration: float,
    config: AppConfig,
) -> None:
    """Legacy per-segment adaptive speed composition."""
    adjusted_clips: list[tuple[float, Path]] = []

    for i, seg in enumerate(segments):
        clip_path = clips_dir / f"clip_{seg.index:04d}.mp3"
        if not clip_path.exists():
            continue

        target_duration = seg.duration
        actual_duration = get_duration(clip_path)

        if config.tts.overlap_protection and i + 1 < len(segments):
            available_duration = segments[i + 1].start - seg.start
            target_duration = min(target_duration, available_duration)

        adjusted_path = clips_dir / f"adjusted_{seg.index:04d}.wav"
        ratio = actual_duration / target_duration if target_duration > 0 else 1.0

        if ratio > config.tts.max_speed_factor:
            _adjust_speed(clip_path, adjusted_path, config.tts.max_speed_factor)
            adjusted_dur = get_duration(adjusted_path)
            if adjusted_dur > target_duration:
                _trim_with_fadeout(adjusted_path, target_duration)
        elif ratio > 1.1:
            _adjust_speed(clip_path, adjusted_path, ratio)
        elif ratio < config.tts.min_speed_factor:
            _adjust_speed(clip_path, adjusted_path, config.tts.min_speed_factor)
        elif ratio < 0.9:
            _adjust_speed(clip_path, adjusted_path, ratio)
        else:
            run_ffmpeg(
                ["-i", str(clip_path), "-ar", "16000", "-ac", "1", str(adjusted_path)],
                desc=f"Convert clip {seg.index}",
            )

        adjusted_clips.append((seg.start, adjusted_path))

    _merge_clips_with_timeline(adjusted_clips, total_duration, output_path)


def _adjust_speed(input_path: Path, output_path: Path, speed: float) -> None:
    """Adjust audio playback speed using ffmpeg atempo filter.

    Supports both speed-up (>1.0) and slow-down (<1.0).
    atempo range is 0.5-2.0 per instance, chains if needed.
    """
    filters = []
    remaining = speed
    if remaining < 0.5:
        while remaining < 0.5:
            filters.append("atempo=0.5")
            remaining /= 0.5
    elif remaining > 2.0:
        while remaining > 2.0:
            filters.append("atempo=2.0")
            remaining /= 2.0
    filters.append(f"atempo={remaining:.4f}")
    filter_str = ",".join(filters)

    run_ffmpeg(
        ["-i", str(input_path), "-filter:a", filter_str,
         "-ar", "16000", "-ac", "1", str(output_path)],
        desc=f"Speed adjust ({speed:.2f}x)",
    )


def _trim_with_fadeout(path: Path, max_duration: float, fade_ms: int = 100) -> None:
    """Trim audio to max_duration with short fade-out to avoid click."""
    fade_start = max(0, max_duration - fade_ms / 1000)
    tmp = path.with_suffix(".trim.wav")
    run_ffmpeg(
        ["-i", str(path),
         "-t", str(max_duration),
         "-af", f"afade=t=out:st={fade_start:.3f}:d={fade_ms / 1000:.3f}",
         "-ar", "16000", "-ac", "1", str(tmp)],
        desc="Trim with fadeout",
    )
    tmp.replace(path)


def _merge_clips_with_timeline(
    clips: list[tuple[float, Path]], total_duration: float, output_path: Path
) -> None:
    """Merge clips into a timeline with silence padding between them."""
    if not clips:
        # Generate silence
        run_ffmpeg(
            ["-f", "lavfi", "-i", f"anullsrc=r=16000:cl=mono",
             "-t", str(total_duration), str(output_path)],
            desc="Generate silence",
        )
        return

    # Build complex filter for mixing clips at specific times
    inputs: list[str] = []
    filter_parts: list[str] = []

    # Add silence base track
    inputs.extend(["-f", "lavfi", "-t", str(total_duration), "-i", f"anullsrc=r=16000:cl=mono"])

    for i, (start_time, clip_path) in enumerate(clips):
        inputs.extend(["-i", str(clip_path)])
        # Delay each clip to its start position (ms)
        delay_ms = int(start_time * 1000)
        filter_parts.append(f"[{i + 1}]adelay={delay_ms}|{delay_ms}[d{i}]")

    # Mix all delayed clips with the silence base
    mix_inputs = "[0]" + "".join(f"[d{i}]" for i in range(len(clips)))
    filter_parts.append(f"{mix_inputs}amix=inputs={len(clips) + 1}:duration=first:normalize=0[out]")

    filter_str = ";".join(filter_parts)

    run_ffmpeg(
        inputs + ["-filter_complex", filter_str, "-map", "[out]",
                  "-ar", "16000", "-ac", "1", str(output_path)],
        desc="Merge clips with timeline",
    )
