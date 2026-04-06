r"""Generate card-style ASS subtitles (rounded rect background + bold text).

Two-layer approach:
  Layer 0 (CardBG):   White rounded rectangle via \p1 vector drawing, Alignment=7
  Layer 1 (CardText): Bold black text centered on the card, Alignment=5

All dimensions scale proportionally from a 720×1280 base resolution.
"""

from pathlib import Path

from src.config import CardSubtitleConfig
from src.utils.logger import logger
from src.utils.srt_utils import parse_srt


def generate_card_ass(
    srt_path: Path,
    video_width: int,
    video_height: int,
    config: CardSubtitleConfig,
    output_path: Path | None = None,
    output_dir: Path | None = None,
) -> Path:
    """Convert SRT to ASS with card-style subtitles.

    Args:
        srt_path: Path to the Vietnamese SRT file.
        video_width: Video width in pixels (used as PlayResX).
        video_height: Video height in pixels (used as PlayResY).
        config: Card subtitle configuration.
        output_path: Explicit path for the ASS file.
        output_dir: Directory for the ASS file (uses <srt_stem>_card.ass).

    Returns:
        Path to the generated ASS file.
    """
    if output_path is None:
        if output_dir is not None:
            output_path = output_dir / (srt_path.stem + "_card.ass")
        else:
            output_path = srt_path.with_name(srt_path.stem + "_card.ass")

    segments = parse_srt(srt_path)
    scale = video_width / 720.0

    # Scale dimensions from 720px base
    font_size = round(config.font_size * scale)
    border_radius = round(config.border_radius * scale)
    padding = round(config.padding * scale)
    line_height = round(config.line_height * scale)
    chars_per_line = config.chars_per_line

    # Card geometry
    card_width = round(video_width * config.card_width_ratio)
    margin_x = (video_width - card_width) // 2
    y_bot = round(video_height * config.bottom_ratio)
    center_x = video_width // 2

    header = _build_ass_header(
        video_width, video_height, font_size, config
    )

    dialogues: list[str] = []
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue

        lines = _break_lines(text, chars_per_line)
        line_count = len(lines)

        # Card height = padding_top + lines * line_height + padding_bottom
        card_height = 2 * padding + line_count * line_height
        top = y_bot - card_height

        # Rounded rectangle drawing
        x1 = margin_x
        x2 = video_width - margin_x
        rect_cmd = _build_rounded_rect(x1, x2, top, y_bot, border_radius)

        # Text center Y
        center_y = top + card_height // 2

        # ASS timestamps
        start_ts = _format_ass_time(seg.start)
        end_ts = _format_ass_time(seg.end)

        # Layer 0: background
        dialogues.append(
            f"Dialogue: 0,{start_ts},{end_ts},CardBG,,0,0,0,,{{\\pos(0,0)\\p1}}{rect_cmd}"
        )

        # Layer 1: text (join lines with \N)
        display_text = "\\N".join(lines)
        dialogues.append(
            f"Dialogue: 1,{start_ts},{end_ts},CardText,,0,0,0,,{{\\pos({center_x},{center_y})}}{display_text}"
        )

    content = header + "\n".join(dialogues) + "\n"
    output_path.write_text(content, encoding="utf-8")

    logger.info(
        f"  Card ASS generated: {output_path.name} "
        f"({len(segments)} segments, PlayRes {video_width}×{video_height})"
    )
    return output_path


def _build_ass_header(
    play_res_x: int,
    play_res_y: int,
    font_size: int,
    config: CardSubtitleConfig,
) -> str:
    """Build ASS header with Script Info and V4+ Styles."""
    font_name = config.font_name
    bg_color = config.bg_color
    text_color = config.text_color

    return (
        "[Script Info]\n"
        "Title: Card Style Subtitles\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_res_x}\n"
        f"PlayResY: {play_res_y}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n"
        "YCbCr Matrix: TV.709\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: CardBG,{font_name},{font_size},{bg_color},&H000000FF,"
        f"{bg_color},&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n"
        f"Style: CardText,{font_name},{font_size},{text_color},&H000000FF,"
        f"{text_color},&H00000000,-1,0,0,0,100,100,1,0,1,0,0,5,0,0,0,1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )


def _build_rounded_rect(x1: int, x2: int, top: int, bot: int, r: int) -> str:
    """Generate ASS \\p1 drawing command for a rounded rectangle.

    Uses cubic bezier curves to approximate circular arcs at corners.
    k = round(0.5523 * r) is the bezier control point offset.
    """
    k = round(0.5523 * r)

    return (
        f"m {x1+r} {top} "
        f"l {x2-r} {top} "
        f"b {x2-r+k} {top} {x2} {top+r-k} {x2} {top+r} "
        f"l {x2} {bot-r} "
        f"b {x2} {bot-r+k} {x2-r+k} {bot} {x2-r} {bot} "
        f"l {x1+r} {bot} "
        f"b {x1+r-k} {bot} {x1} {bot-r+k} {x1} {bot-r} "
        f"l {x1} {top+r} "
        f"b {x1} {top+r-k} {x1+r-k} {top} {x1+r} {top}"
    )


def _break_lines(text: str, chars_per_line: int) -> list[str]:
    """Break text into lines at word boundaries.

    Rules:
    - ≤ chars_per_line → 1 line
    - ≤ 2 * chars_per_line → 2 lines, break at nearest word boundary to midpoint
    - > 2 * chars_per_line → 3 lines, break targeting equal lengths
    """
    text = text.replace("\\N", " ").replace("\n", " ").strip()

    if len(text) <= chars_per_line:
        return [text]

    if len(text) <= 2 * chars_per_line:
        return _split_at_n_points(text, 1)

    return _split_at_n_points(text, 2)


def _split_at_n_points(text: str, n: int) -> list[str]:
    """Split text into n+1 roughly equal parts at word boundaries."""
    words = text.split()
    if len(words) <= n:
        return [text]

    total_len = len(text)
    target_len = total_len / (n + 1)

    lines: list[str] = []
    current_words: list[str] = []
    cumulative_len = 0
    split_count = 0

    for word in words:
        word_addition = (1 if current_words else 0) + len(word)
        new_cumulative = cumulative_len + word_addition

        if split_count < n and current_words:
            target = target_len * (split_count + 1)
            if new_cumulative >= target:
                dist_before = abs(cumulative_len - target)
                dist_after = abs(new_cumulative - target)

                if dist_before <= dist_after:
                    lines.append(" ".join(current_words))
                    current_words = [word]
                    cumulative_len = new_cumulative
                    split_count += 1
                else:
                    current_words.append(word)
                    cumulative_len = new_cumulative
                    lines.append(" ".join(current_words))
                    current_words = []
                    split_count += 1
            else:
                current_words.append(word)
                cumulative_len = new_cumulative
        else:
            current_words.append(word)
            cumulative_len = new_cumulative

    if current_words:
        lines.append(" ".join(current_words))

    return lines


def _format_ass_time(seconds: float) -> str:
    """Convert seconds to ASS timestamp format H:MM:SS.cc (centiseconds)."""
    total_cs = round(seconds * 100)
    h = total_cs // 360000
    total_cs %= 360000
    m = total_cs // 6000
    total_cs %= 6000
    s = total_cs // 100
    cs = total_cs % 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"
