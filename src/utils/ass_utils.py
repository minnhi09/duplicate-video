"""Parse ASS (Advanced SubStation Alpha) subtitle files into Segment list."""

import re
from pathlib import Path

from src.models import Segment
from src.utils.logger import logger

# Regex to strip ASS override tags: {\...}
_TAG_RE = re.compile(r"\{[^}]*\}")


def parse_ass(ass_path: Path) -> list[Segment]:
    """Parse ASS file Dialogue lines into a list of Segments.

    Filters out drawing layers (lines containing \\p1 tag or CardBG style).
    Strips ASS override tags and converts \\N to spaces.

    Args:
        ass_path: Path to the ASS file.

    Returns:
        List of Segment with index, start, end, and cleaned text.
    """
    content = ass_path.read_text(encoding="utf-8")
    segments: list[Segment] = []
    idx = 1

    for line in content.splitlines():
        line = line.strip()
        if not line.startswith("Dialogue:"):
            continue

        # Dialogue: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
        # Split on comma, max 10 parts (Text field may contain commas)
        parts = line.split(",", 9)
        if len(parts) < 10:
            continue

        style = parts[3].strip()
        text_field = parts[9]

        # Skip drawing layers (CardBG style or \p1 drawing tag)
        if style == "CardBG" or "\\p1" in text_field:
            continue

        # Parse timestamps
        start = _parse_ass_time(parts[1].strip())
        end = _parse_ass_time(parts[2].strip())

        if start is None or end is None:
            continue

        # Clean text: strip ASS tags, convert \N to space
        text = _TAG_RE.sub("", text_field)
        text = text.replace("\\N", " ").replace("\\n", " ").strip()

        if not text:
            continue

        segments.append(Segment(index=idx, start=start, end=end, text=text))
        idx += 1

    logger.debug(f"  Parsed {len(segments)} segments from ASS: {ass_path.name}")
    return segments


def _parse_ass_time(ts: str) -> float | None:
    """Parse ASS timestamp H:MM:SS.cc to seconds.

    Format: H:MM:SS.cc (centiseconds, single-digit hour).
    """
    match = re.match(r"(\d+):(\d{2}):(\d{2})\.(\d{2})", ts)
    if not match:
        return None
    h, m, s, cs = int(match[1]), int(match[2]), int(match[3]), int(match[4])
    return h * 3600 + m * 60 + s + cs / 100.0
