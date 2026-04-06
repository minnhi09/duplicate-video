"""SRT file parsing and writing utilities."""

from pathlib import Path

import pysrt

from src.models import Segment


def parse_srt(srt_path: Path) -> list[Segment]:
    """Parse an SRT file into a list of Segments."""
    subs = pysrt.open(str(srt_path), encoding="utf-8")
    segments: list[Segment] = []
    for sub in subs:
        start = _sub_time_to_seconds(sub.start)
        end = _sub_time_to_seconds(sub.end)
        segments.append(Segment(index=sub.index, start=start, end=end, text=sub.text))
    return segments


def write_srt(segments: list[Segment], output_path: Path) -> None:
    """Write a list of Segments to an SRT file."""
    subs = pysrt.SubRipFile()
    for seg in segments:
        item = pysrt.SubRipItem(
            index=seg.index,
            start=_seconds_to_sub_time(seg.start),
            end=_seconds_to_sub_time(seg.end),
            text=seg.text,
        )
        subs.append(item)
    subs.save(str(output_path), encoding="utf-8")


def split_srt_to_words(srt_path: Path, output_path: Path | None = None) -> Path:
    """Split SRT segments into word-level segments for word-by-word display.

    Each word gets an equal portion of the original segment's duration.

    Args:
        srt_path: Path to the input SRT file.
        output_path: Path for the word-level SRT. Defaults to <name>_words.srt.

    Returns:
        Path to the generated word-level SRT file.
    """
    if output_path is None:
        output_path = srt_path.with_name(srt_path.stem + "_words.srt")

    segments = parse_srt(srt_path)
    word_segments: list[Segment] = []
    idx = 1

    for seg in segments:
        words = seg.text.split()
        if not words:
            continue

        duration_per_word = seg.duration / len(words)

        for i, word in enumerate(words):
            word_start = seg.start + i * duration_per_word
            word_end = seg.start + (i + 1) * duration_per_word
            word_segments.append(Segment(
                index=idx,
                start=word_start,
                end=word_end,
                text=word,
            ))
            idx += 1

    write_srt(word_segments, output_path)
    return output_path


def _sub_time_to_seconds(t: pysrt.SubRipTime) -> float:
    """Convert SubRipTime to seconds."""
    return t.hours * 3600 + t.minutes * 60 + t.seconds + t.milliseconds / 1000.0


def _seconds_to_sub_time(seconds: float) -> pysrt.SubRipTime:
    """Convert seconds to SubRipTime."""
    ms = int(round(seconds * 1000))
    hours = ms // 3_600_000
    ms %= 3_600_000
    minutes = ms // 60_000
    ms %= 60_000
    secs = ms // 1000
    millis = ms % 1000
    return pysrt.SubRipTime(hours=hours, minutes=minutes, seconds=secs, milliseconds=millis)
