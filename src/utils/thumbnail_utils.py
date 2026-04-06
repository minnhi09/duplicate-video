"""Thumbnail generation utilities: frame selection, branding, resize."""

import statistics
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat

from src.utils.ffmpeg_utils import extract_frame, get_duration
from src.utils.logger import logger

# Platform target sizes (width, height)
PLATFORM_SIZES: dict[str, tuple[int, int]] = {
    "landscape": (1280, 720),
    "portrait": (1080, 1920),
    "square": (1080, 1080),
}

# Font search paths (macOS → Linux → fallback)
_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def _find_font(size: int = 40) -> ImageFont.FreeTypeFont:
    """Find a Vietnamese-capable font, fallback to default."""
    for fpath in _FONT_CANDIDATES:
        if Path(fpath).exists():
            try:
                return ImageFont.truetype(fpath, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Frame selection
# ---------------------------------------------------------------------------


def select_best_frame(
    video_path: Path, sample_count: int = 10, work_dir: Path | None = None
) -> tuple[Path, float]:
    """Extract candidate frames and select the best one by visual quality.

    Scoring: brightness (avoid too dark/bright) + contrast + sharpness.

    Args:
        video_path: Path to video file.
        sample_count: Number of frames to evaluate.
        work_dir: Directory for temporary frame files (auto-cleaned if None).

    Returns:
        (best_frame_path, timestamp_seconds).
    """
    duration = get_duration(video_path)
    # Sample between 10%–90% of video to avoid intro/outro
    timestamps = [
        duration * (0.10 + 0.80 * i / max(sample_count - 1, 1))
        for i in range(sample_count)
    ]

    use_temp = work_dir is None
    if use_temp:
        tmp = tempfile.mkdtemp(prefix="thumb_")
        work_dir = Path(tmp)

    best_score = -1.0
    best_path: Path | None = None
    best_ts = timestamps[len(timestamps) // 2]  # default: middle

    for idx, ts in enumerate(timestamps):
        frame_path = work_dir / f"thumb_candidate_{idx:02d}.jpg"
        try:
            extract_frame(video_path, ts, frame_path)
            score = _score_frame(frame_path)
            logger.debug(f"  Frame t={ts:.1f}s score={score:.2f}")
            if score > best_score:
                best_score = score
                best_path = frame_path
                best_ts = ts
        except Exception as e:
            logger.debug(f"  Frame extraction failed at t={ts:.1f}s: {e}")

    if best_path is None:
        # Fallback: extract middle frame
        best_path = work_dir / "thumb_fallback.jpg"
        extract_frame(video_path, duration * 0.5, best_path)
        best_ts = duration * 0.5

    logger.info(f"  Best thumbnail frame: t={best_ts:.1f}s (score={best_score:.2f})")
    return best_path, best_ts


def _score_frame(frame_path: Path) -> float:
    """Score a frame for thumbnail quality (0-1 scale).

    Composite of brightness, contrast, and sharpness.
    """
    img = Image.open(frame_path).convert("L")  # grayscale

    stat = ImageStat.Stat(img)
    mean_brightness = stat.mean[0]  # 0-255
    std_dev = stat.stddev[0]  # contrast proxy

    # Brightness score: peak at ~130, penalize extremes
    brightness_score = 1.0 - abs(mean_brightness - 130) / 130
    brightness_score = max(0, brightness_score)

    # Contrast score: higher std dev = better (normalize to 0-1)
    contrast_score = min(std_dev / 80.0, 1.0)

    # Sharpness score: Laplacian variance (via edge filter)
    edges = img.filter(ImageFilter.FIND_EDGES)
    edge_stat = ImageStat.Stat(edges)
    sharpness = edge_stat.var[0] if edge_stat.var else 0
    sharpness_score = min(sharpness / 2000.0, 1.0)

    return 0.25 * brightness_score + 0.30 * contrast_score + 0.45 * sharpness_score


# ---------------------------------------------------------------------------
# Branding overlays
# ---------------------------------------------------------------------------


def apply_branding(
    frame_path: Path,
    output_path: Path,
    title: str = "",
    logo_path: Path | None = None,
    gradient: bool = True,
    text_overlay: bool = True,
    logo_overlay: bool = True,
) -> Path:
    """Apply text, logo, and gradient overlays to a thumbnail frame.

    Args:
        frame_path: Source frame image.
        output_path: Where to save the branded thumbnail.
        title: Vietnamese title text to overlay.
        logo_path: Path to logo PNG (with alpha). None = skip.
        gradient: Apply dark gradient at bottom.
        text_overlay: Whether to draw title text.
        logo_overlay: Whether to draw logo.

    Returns:
        output_path.
    """
    img = Image.open(frame_path).convert("RGBA")
    w, h = img.size

    # 1. Gradient overlay (bottom 40%)
    if gradient:
        img = _apply_gradient(img)

    # 2. Title text (bottom center, on gradient)
    if text_overlay and title:
        img = _apply_title_text(img, title)

    # 3. Logo overlay (top right)
    if logo_overlay and logo_path and Path(logo_path).exists():
        img = _apply_logo(img, Path(logo_path))

    # Save as RGB (JPEG doesn't support alpha)
    img.convert("RGB").save(output_path, "JPEG", quality=95)
    return output_path


def _apply_gradient(img: Image.Image) -> Image.Image:
    """Apply dark gradient overlay on the bottom 40% of the image."""
    w, h = img.size
    gradient = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(gradient)

    gradient_start = int(h * 0.55)
    for y in range(gradient_start, h):
        alpha = int(180 * (y - gradient_start) / (h - gradient_start))
        draw.line([(0, y), (w, y)], fill=(0, 0, 0, alpha))

    return Image.alpha_composite(img, gradient)


def _apply_title_text(img: Image.Image, title: str) -> Image.Image:
    """Draw title text on the bottom of the image."""
    w, h = img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Scale font size based on image width
    font_size = max(24, w // 22)
    font = _find_font(font_size)

    # Word wrap
    max_chars = max(15, w // (font_size // 2 + 2))
    lines = _wrap_text(title, max_chars)
    text_block = "\n".join(lines)

    # Calculate text position (bottom center, above bottom edge)
    bbox = draw.multiline_textbbox((0, 0), text_block, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = (w - text_w) // 2
    y = h - text_h - int(h * 0.06)

    # Draw text shadow (black outline)
    shadow_offset = max(2, font_size // 20)
    for dx in range(-shadow_offset, shadow_offset + 1):
        for dy in range(-shadow_offset, shadow_offset + 1):
            if dx == 0 and dy == 0:
                continue
            draw.multiline_text(
                (x + dx, y + dy), text_block, font=font,
                fill=(0, 0, 0, 200), align="center",
            )

    # Draw main text (white)
    draw.multiline_text(
        (x, y), text_block, font=font,
        fill=(255, 255, 255, 255), align="center",
    )

    return Image.alpha_composite(img, overlay)


def _apply_logo(img: Image.Image, logo_path: Path) -> Image.Image:
    """Overlay logo at top-right corner."""
    w, h = img.size
    logo = Image.open(logo_path).convert("RGBA")

    # Scale logo to ~10% of image width
    logo_w = int(w * 0.10)
    logo_h = int(logo.height * logo_w / logo.width)
    logo = logo.resize((logo_w, logo_h), Image.LANCZOS)

    # Apply opacity
    alpha = logo.split()[3]
    alpha = alpha.point(lambda p: int(p * 0.7))
    logo.putalpha(alpha)

    # Position: top-right with padding
    padding = int(w * 0.02)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    overlay.paste(logo, (w - logo_w - padding, padding))

    return Image.alpha_composite(img, overlay)


def _wrap_text(text: str, max_chars: int) -> list[str]:
    """Simple word-wrap for Vietnamese text."""
    words = text.split()
    lines: list[str] = []
    current = ""

    for word in words:
        if current and len(current) + 1 + len(word) > max_chars:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()

    if current:
        lines.append(current)

    # Limit to 3 lines max
    if len(lines) > 3:
        lines = lines[:3]
        lines[2] = lines[2][:max_chars - 3] + "..."

    return lines


# ---------------------------------------------------------------------------
# Platform resize
# ---------------------------------------------------------------------------


def resize_for_platform(
    image_path: Path,
    output_path: Path,
    platform: str = "landscape",
    quality: int = 95,
) -> Path:
    """Resize and center-crop image for a target platform.

    Args:
        image_path: Source image.
        output_path: Where to save resized image.
        platform: One of "landscape", "portrait", "square".
        quality: JPEG quality.

    Returns:
        output_path.
    """
    if platform not in PLATFORM_SIZES:
        logger.warning(f"  Unknown platform '{platform}', using landscape")
        platform = "landscape"

    target_w, target_h = PLATFORM_SIZES[platform]
    img = Image.open(image_path).convert("RGB")
    src_w, src_h = img.size

    # Scale to cover target dimensions, then center crop
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    img = img.resize((new_w, new_h), Image.LANCZOS)

    # Center crop
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    img = img.crop((left, top, left + target_w, top + target_h))

    img.save(output_path, "JPEG", quality=quality)
    logger.debug(f"  Thumbnail resized: {platform} ({target_w}×{target_h})")
    return output_path
