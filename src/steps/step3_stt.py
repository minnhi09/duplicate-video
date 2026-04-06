"""Step 3: Speech-to-Text using OpenAI Whisper."""

import time
from difflib import SequenceMatcher
from pathlib import Path

import whisper

from src.config import AppConfig
from src.models import Segment, StepResult
from src.utils.device import get_whisper_transcribe_params, resolve_torch_device
from src.utils.logger import logger
from src.utils.srt_utils import write_srt


def transcribe_audio(
    audio_path: Path, output_dir: Path, config: AppConfig
) -> StepResult:
    """Transcribe Chinese audio to SRT using Whisper.

    Args:
        audio_path: Path to the WAV audio file (16kHz mono).
        output_dir: Directory to save the SRT output.
        config: Application configuration.

    Returns:
        StepResult with output_files = [transcript_zh.srt].
    """
    start_time = time.time()
    srt_path = output_dir / "transcript_zh.srt"

    try:
        logger.debug(f"  Loading Whisper model: {config.stt.model}")
        device = resolve_torch_device(config.stt.device)
        logger.debug(f"  Using device: {device}")

        try:
            model = whisper.load_model(config.stt.model, device=device)
        except Exception as e:
            if device == "mps":
                logger.warning(f"  MPS model load failed ({e}), falling back to CPU")
                device = "cpu"
                model = whisper.load_model(config.stt.model, device=device)
            else:
                raise

        whisper_params = get_whisper_transcribe_params(device)
        logger.debug(f"  Whisper params: fp16={whisper_params['fp16']}, "
                     f"word_timestamps={whisper_params['word_timestamps']}")

        logger.debug("  Transcribing audio...")
        try:
            result = model.transcribe(
                str(audio_path),
                language=config.stt.language,
                verbose=False,
                **whisper_params,
            )
        except Exception as e:
            if device == "mps":
                logger.warning(f"  MPS transcription failed ({e}), retrying on CPU")
                device = "cpu"
                model = whisper.load_model(config.stt.model, device=device)
                whisper_params = get_whisper_transcribe_params(device)
                result = model.transcribe(
                    str(audio_path),
                    language=config.stt.language,
                    verbose=False,
                    **whisper_params,
                )
            else:
                raise

        # Convert Whisper segments to our Segment model
        raw_segments = result.get("segments", [])
        segments = _process_segments(raw_segments)

        # Deduplicate similar consecutive segments (Whisper artifact)
        segments = _deduplicate_segments(segments)

        if not segments:
            logger.warning("  No speech detected in audio!")
            return StepResult(
                step_name="stt",
                success=True,
                output_files=[str(srt_path)],
                duration_seconds=time.time() - start_time,
                error="No speech detected",
            )

        # Write SRT file
        write_srt(segments, srt_path)
        logger.info(f"  Transcribed {len(segments)} segments → {srt_path.name}")

        return StepResult(
            step_name="stt",
            success=True,
            output_files=[str(srt_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        return StepResult(
            step_name="stt",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _process_segments(raw_segments: list[dict]) -> list[Segment]:
    """Process raw Whisper segments: merge short ones, split long ones."""
    segments: list[Segment] = []

    for i, seg in enumerate(raw_segments):
        s = Segment(
            index=i + 1,
            start=seg["start"],
            end=seg["end"],
            text=seg["text"].strip(),
        )
        if not s.text:
            continue

        # Merge with previous segment if too short (< 1s)
        if segments and s.duration < 1.0:
            prev = segments[-1]
            if s.start - prev.end < 0.5:
                prev.end = s.end
                prev.text = prev.text + s.text
                continue

        # Split long segments (> 15s) at Chinese punctuation
        if s.duration > 15.0:
            split = _split_long_segment(s)
            segments.extend(split)
        else:
            segments.append(s)

    # Re-index
    for i, seg in enumerate(segments):
        seg.index = i + 1

    return segments


def _split_long_segment(segment: Segment) -> list[Segment]:
    """Split a long segment at Chinese punctuation marks."""
    text = segment.text
    punctuation = "。！？；，、"
    split_points: list[int] = []

    for i, ch in enumerate(text):
        if ch in punctuation:
            split_points.append(i + 1)

    if not split_points:
        return [segment]

    # Find the midpoint split
    mid = len(text) // 2
    best = min(split_points, key=lambda p: abs(p - mid))

    part1 = text[:best].strip()
    part2 = text[best:].strip()

    if not part1 or not part2:
        return [segment]

    mid_time = segment.start + (segment.duration * best / len(text))

    return [
        Segment(index=0, start=segment.start, end=mid_time, text=part1),
        Segment(index=0, start=mid_time, end=segment.end, text=part2),
    ]


def _deduplicate_segments(segments: list[Segment]) -> list[Segment]:
    """Remove consecutive duplicate/near-duplicate segments (Whisper artifact).

    Merges segments that have ≥80% text similarity and are time-adjacent (gap < 0.5s).
    """
    if len(segments) < 2:
        return segments

    deduped = [segments[0]]
    for seg in segments[1:]:
        prev = deduped[-1]
        gap = seg.start - prev.end
        if gap < 0.5 and _text_similarity(prev.text, seg.text) >= 0.8:
            prev.end = max(prev.end, seg.end)
            if len(seg.text) > len(prev.text):
                prev.text = seg.text
            logger.debug(f"  Merged duplicate segment: '{seg.text[:30]}...'")
        else:
            deduped.append(seg)

    if len(deduped) < len(segments):
        logger.info(f"  Deduplicated: {len(segments)} → {len(deduped)} segments")

    # Re-index
    for i, seg in enumerate(deduped):
        seg.index = i + 1

    return deduped


def _text_similarity(a: str, b: str) -> float:
    """Compute text similarity ratio using SequenceMatcher."""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()
