"""Step 6: Blur hardcoded subtitles using user-defined regions.

Reads blur regions from a JSON file (blur_regions.json) in the job directory.
Each region specifies position (percentage-based), size, and time range.
No OCR dependency — regions are manually defined by the user.

The --blur-regions CLI flag controls how regions are resolved:
  - path   → copy specified file into job dir
  - default → copy blur_regions.json from project root
  - skip/None → skip blur entirely (copy video as-is)
"""

import json
import logging
import shutil
import subprocess
import time
from pathlib import Path

import cv2
from rich.table import Table

from src.config import AppConfig
from src.models import StepResult
from src.utils.device import resolve_video_encoder
from src.utils.ffmpeg_utils import get_duration, get_video_info, run_ffmpeg
from src.utils.logger import console, logger


def _resolve_blur_regions(
    blur_regions_flag: str | None, output_dir: Path, config: AppConfig
) -> None:
    """Resolve blur regions file into the job directory based on the CLI flag.

    Args:
        blur_regions_flag: CLI flag value — path, "default", "auto", "skip", or None.
        output_dir: Job directory where blur_regions.json should be placed.
        config: Application configuration.
    """
    regions_path = output_dir / config.blur.regions_file

    # Already exists in job dir (e.g. from a previous run) — use it
    if regions_path.exists():
        logger.debug(f"  Using existing blur regions: {regions_path.name}")
        return

    # No flag or skip → do nothing, blur step will copy video as-is
    if blur_regions_flag is None or blur_regions_flag.lower() == "skip":
        logger.debug("  Blur regions: skip (no --blur-regions flag or --blur-regions skip)")
        return

    # "auto" → use OCR to auto-detect subtitle regions
    if blur_regions_flag.lower() == "auto":
        video_path = output_dir / "video_only.mp4"
        if not video_path.exists():
            raise FileNotFoundError(
                f"Video file not found for OCR detection: {video_path}"
            )

        try:
            from src.utils.ocr_utils import generate_blur_regions_from_ocr

            success = generate_blur_regions_from_ocr(
                video_path=video_path,
                output_path=regions_path,
                sample_count=config.blur.ocr_sample_count,
                min_confidence=config.blur.ocr_min_confidence,
                min_frame_ratio=config.blur.ocr_min_frame_ratio,
                padding_pct=config.blur.ocr_padding_pct,
            )

            if success:
                return

            # OCR found nothing — fallback to default template if available
            default_path = Path("blur_regions.json")
            if default_path.exists():
                shutil.copy2(default_path, regions_path)
                logger.warning(
                    "  OCR auto-detect found no subtitle regions, "
                    f"falling back to default: {default_path}"
                )
            else:
                logger.warning(
                    "  OCR auto-detect found no subtitle regions "
                    "and no default blur_regions.json exists — blur will be skipped"
                )
        except ImportError as e:
            logger.error(f"  OCR library not installed: {e}")
            raise
        return

    # "default" → copy from project root
    if blur_regions_flag.lower() == "default":
        default_path = Path("blur_regions.json")
        if not default_path.exists():
            raise FileNotFoundError(
                f"Default blur regions file not found: {default_path.resolve()}"
            )
        shutil.copy2(default_path, regions_path)
        logger.debug(f"  Copied default blur regions → {regions_path.name}")
        return

    # Treat as a file path
    source_path = Path(blur_regions_flag)
    if not source_path.exists():
        raise FileNotFoundError(f"Blur regions file not found: {source_path}")
    shutil.copy2(source_path, regions_path)
    logger.debug(f"  Copied blur regions from {source_path} → {regions_path.name}")


def _display_blur_summary(
    regions: list[dict], frame_w: int, frame_h: int, duration: float
) -> None:
    """Display a summary table of blur regions using rich (DEBUG level only)."""
    if not regions:
        return

    if not logger.isEnabledFor(logging.DEBUG):
        return

    frame_area = frame_w * frame_h

    table = Table(title="Blur Regions Summary", show_lines=True)
    table.add_column("#", justify="center", style="cyan", width=3)
    table.add_column("Label", style="white", max_width=20)
    table.add_column("Position (px)", justify="center")
    table.add_column("Size (px)", justify="center")
    table.add_column("% Frame", justify="center")
    table.add_column("Time Range", justify="center")

    for i, r in enumerate(regions):
        area_pct = (r["w"] * r["h"]) / frame_area * 100 if frame_area > 0 else 0
        time_desc = (
            "all"
            if r["start"] == 0.0 and r["end"] >= duration
            else f"{r['start']:.1f}s – {r['end']:.1f}s"
        )
        table.add_row(
            str(i + 1),
            r.get("label", ""),
            f"({r['x']}, {r['y']})",
            f"{r['w']}×{r['h']}",
            f"{area_pct:.1f}%",
            time_desc,
        )

    console.print()
    console.print(table)
    console.print()


def blur_subtitles(
    video_path: Path, output_dir: Path, config: AppConfig,
    blur_regions_flag: str | None = None,
) -> StepResult:
    """Apply blur to user-defined regions on the video.

    Args:
        video_path: Path to the video-only file.
        output_dir: Directory to save the blurred video.
        config: Application configuration.
        blur_regions_flag: CLI flag — path, "default", "skip", or None.

    Returns:
        StepResult with output_files = [video_blurred.mp4].
    """
    start_time = time.time()
    output_path = output_dir / "video_blurred.mp4"
    regions_path = output_dir / config.blur.regions_file

    try:
        # Resolve blur regions based on CLI flag
        _resolve_blur_regions(blur_regions_flag, output_dir, config)

        # If no regions file after resolution, skip blur and copy video as-is
        if not regions_path.exists():
            logger.info(f"  No blur regions file found ({config.blur.regions_file}), copying video as-is.")
            run_ffmpeg(
                ["-i", str(video_path), "-c", "copy", str(output_path)],
                desc="Copy video",
            )
            return StepResult(
                step_name="blur",
                success=True,
                output_files=[str(output_path)],
                duration_seconds=time.time() - start_time,
            )

        video_info = get_video_info(video_path)
        duration = get_duration(video_path)
        frame_h = video_info["height"]
        frame_w = video_info["width"]
        fps = video_info["fps"]

        # Load and validate blur regions
        logger.debug(f"  Loading blur regions from {regions_path.name}...")
        regions = _load_blur_regions(regions_path, frame_w, frame_h, duration)

        if not regions:
            logger.info("  No valid blur regions found, copying video as-is.")
            run_ffmpeg(
                ["-i", str(video_path), "-c", "copy", str(output_path)],
                desc="Copy video",
            )
            return StepResult(
                step_name="blur",
                success=True,
                output_files=[str(output_path)],
                duration_seconds=time.time() - start_time,
            )

        # Display blur regions summary table
        _display_blur_summary(regions, frame_w, frame_h, duration)

        logger.info(f"  Applying {len(regions)} blur region(s)...")
        for i, r in enumerate(regions):
            time_desc = f"{r['start']:.1f}s-{r['end']:.1f}s" if r["end"] < duration else "all"
            label = r.get("label", "")
            logger.debug(f"    Region {i+1}: {r['x']},{r['y']} {r['w']}x{r['h']}px [{time_desc}]{f' ({label})' if label else ''}")

        _apply_blur_opencv(
            video_path, output_path, regions,
            frame_w, frame_h, fps, config,
        )

        logger.info(f"  Blur complete: {output_path.name}")

        return StepResult(
            step_name="blur",
            success=True,
            output_files=[str(output_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Subtitle blur failed: {e}")
        return StepResult(
            step_name="blur",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _parse_time(value: str | int | float, duration: float) -> float | None:
    """Parse a time value to seconds.

    Supports:
    - "all" → 0.0 for start, duration for end
    - "HH:MM:SS" or "H:MM:SS"
    - "MM:SS" or "M:SS"
    - Numeric seconds (int or float)

    Returns seconds as float, or None if invalid.
    """
    if isinstance(value, (int, float)):
        return float(value)

    if not isinstance(value, str):
        return None

    value = value.strip()

    if value.lower() == "all":
        # Caller distinguishes start vs end by context; return sentinel
        return -1.0  # handled by caller

    # Try numeric
    try:
        return float(value)
    except ValueError:
        pass

    # Try HH:MM:SS or MM:SS
    parts = value.split(":")
    try:
        if len(parts) == 3:
            h, m, s = parts
            return int(h) * 3600 + int(m) * 60 + float(s)
        elif len(parts) == 2:
            m, s = parts
            return int(m) * 60 + float(s)
    except (ValueError, TypeError):
        pass

    return None


def _load_blur_regions(
    regions_path: Path,
    frame_w: int,
    frame_h: int,
    duration: float,
) -> list[dict]:
    """Load blur regions from JSON file and convert percentages to pixels.

    Expected JSON format:
    {
      "regions": [
        {
          "x": 10,        // left edge, percentage (0-100)
          "y": 85,        // top edge, percentage (0-100)
          "width": 80,    // width, percentage (0-100)
          "height": 10,   // height, percentage (0-100)
          "start": "all", // "all", "HH:MM:SS", "MM:SS", or seconds (float)
          "end": "all",   // "all", "HH:MM:SS", "MM:SS", or seconds (float)
          "label": "bottom subtitle"  // optional description
        }
      ]
    }

    Returns list of pixel-based regions: {x, y, w, h, start, end, label}.
    """
    with open(regions_path) as f:
        data = json.load(f)

    raw_regions = data.get("regions", [])
    if not raw_regions:
        return []

    pixel_regions: list[dict] = []

    for i, r in enumerate(raw_regions):
        # Validate required fields
        missing = [f for f in ("x", "y", "width", "height", "start", "end") if f not in r]
        if missing:
            logger.warning(f"  Region {i+1}: missing {missing}, skipping.")
            continue

        # Convert percentage to pixels
        x = int(r["x"] / 100.0 * frame_w)
        y = int(r["y"] / 100.0 * frame_h)
        w = int(r["width"] / 100.0 * frame_w)
        h = int(r["height"] / 100.0 * frame_h)

        # Clamp to frame bounds
        x = max(0, min(x, frame_w - 1))
        y = max(0, min(y, frame_h - 1))
        w = min(w, frame_w - x)
        h = min(h, frame_h - y)

        # Parse time
        start_raw = _parse_time(r["start"], duration)
        end_raw = _parse_time(r["end"], duration)

        if start_raw is None or end_raw is None:
            logger.warning(f"  Region {i+1}: invalid time format, skipping.")
            continue

        # Handle "all" sentinel
        start = 0.0 if start_raw == -1.0 else start_raw
        end = duration if end_raw == -1.0 else end_raw

        if w <= 0 or h <= 0:
            logger.warning(f"  Region {i+1}: zero-size region after clamping, skipping.")
            continue

        pixel_regions.append({
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "start": start,
            "end": end,
            "label": r.get("label", ""),
        })

    return pixel_regions


def _apply_blur_opencv(
    video_path: Path,
    output_path: Path,
    regions: list[dict],
    frame_w: int,
    frame_h: int,
    fps: float,
    config: AppConfig,
) -> None:
    """Apply blur to defined regions using OpenCV frame-by-frame + ffmpeg pipe.

    Memory usage: O(1 frame). Frames are read one at a time, blur is applied
    in-place, and then piped to ffmpeg for encoding.
    """
    strength = config.blur.blur_strength
    ksize = strength * 2 + 1  # Gaussian kernel must be odd

    # Pre-sort regions by start time for efficient lookup
    sorted_regions = sorted(regions, key=lambda r: r["start"])

    encoder = resolve_video_encoder(config.output.hw_accel, config.output.video_codec)
    encode_args = ["-c:v", encoder["codec"]] + encoder["extra_args"]
    if encoder["codec"] == config.output.video_codec:
        encode_args += ["-preset", "medium", "-crf", "23"]

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-f", "rawvideo",
        "-pix_fmt", "bgr24",
        "-s", f"{frame_w}x{frame_h}",
        "-r", str(fps),
        "-i", "pipe:0",
    ] + encode_args + [str(output_path)]

    logger.debug(f"  ffmpeg pipe cmd: {' '.join(ffmpeg_cmd)}")

    ffmpeg_proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    cap = cv2.VideoCapture(str(video_path))
    frame_count = 0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            current_time = frame_count / fps

            # Apply all active blur regions for this timestamp
            for region in sorted_regions:
                if region["end"] < current_time:
                    continue
                if region["start"] > current_time:
                    continue  # Don't break — regions may overlap in time

                x, y = region["x"], region["y"]
                w, h = region["w"], region["h"]

                if w > 0 and h > 0:
                    roi = frame[y:y + h, x:x + w]
                    frame[y:y + h, x:x + w] = cv2.GaussianBlur(roi, (ksize, ksize), 0)

            ffmpeg_proc.stdin.write(frame.tobytes())
            frame_count += 1

    finally:
        cap.release()
        ffmpeg_proc.stdin.close()
        ffmpeg_proc.wait()

        if ffmpeg_proc.returncode != 0:
            stderr = ffmpeg_proc.stderr.read().decode() if ffmpeg_proc.stderr else ""
            raise RuntimeError(f"ffmpeg blur encoding failed: {stderr}")


def generate_blur_template(output_path: Path) -> None:
    """Generate a template blur_regions.json file with common presets."""
    template = {
        "regions": [
            {
                "x": 10,
                "y": 85,
                "width": 80,
                "height": 10,
                "start": "all",
                "end": "all",
                "label": "bottom subtitle"
            }
        ]
    }

    with open(output_path, "w") as f:
        json.dump(template, f, indent=2, ensure_ascii=False)

    logger.info(f"  Template saved: {output_path}")
