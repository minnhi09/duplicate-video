"""Step: Human preview of blur regions before applying blur.

Extracts sample frames, draws blur region overlays, and lets the user
approve, edit the regions JSON, or skip blur entirely.
"""

import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import cv2
from rich.table import Table

from src.config import AppConfig
from src.models import StepResult
from src.utils.ffmpeg_utils import get_duration, get_video_info
from src.utils.logger import console, logger


def preview_blur_regions(
    video_path: Path, output_dir: Path, config: AppConfig
) -> StepResult:
    """Preview blur regions on sample frames and prompt user for approval.

    If --blur-regions auto is set and no regions file exists yet, this step
    triggers OCR auto-detection before showing the preview.

    Args:
        video_path: Path to the video-only file.
        output_dir: Job directory.
        config: Application configuration.

    Returns:
        StepResult indicating user's decision (approve/skip).
    """
    start_time = time.time()
    regions_path = output_dir / config.blur.regions_file

    # Skip if human review is disabled
    if not config.human_review.enabled or not config.human_review.blur:
        logger.info("  Human blur preview disabled, skipping.")
        return StepResult(
            step_name="blur_preview",
            success=True,
            duration_seconds=time.time() - start_time,
        )

    try:
        # If --blur-regions auto and no regions file yet, trigger OCR detection
        blur_flag = config.pipeline.blur_regions
        if (
            blur_flag
            and blur_flag.lower() == "auto"
            and not regions_path.exists()
        ):
            from src.steps.step6_blur import _resolve_blur_regions
            _resolve_blur_regions(blur_flag, output_dir, config)

        # Skip if no blur regions file
        if not regions_path.exists():
            logger.info("  No blur regions file found, skipping preview.")
            return StepResult(
                step_name="blur_preview",
                success=True,
                duration_seconds=time.time() - start_time,
            )

        video_info = get_video_info(video_path)
        duration = get_duration(video_path)
        frame_w = video_info["width"]
        frame_h = video_info["height"]

        # Load regions
        with open(regions_path) as f:
            data = json.load(f)
        raw_regions = data.get("regions", [])

        if not raw_regions:
            logger.info("  No blur regions defined, skipping preview.")
            return StepResult(
                step_name="blur_preview",
                success=True,
                duration_seconds=time.time() - start_time,
            )

        # Display regions table
        _display_regions_table(raw_regions, frame_w, frame_h)

        # Extract and annotate sample frames
        preview_paths = _generate_preview_frames(
            video_path, output_dir, raw_regions, frame_w, frame_h, duration
        )

        if preview_paths:
            console.print()
            console.print("  📸 Preview images saved:")
            for p in preview_paths:
                console.print(f"    [cyan]{p}[/cyan]")

            # Auto-open preview
            if config.human_review.auto_open_preview:
                _open_preview(preview_paths[0])

        console.print()

        # Interactive prompt
        is_ocr_auto = (
            blur_flag
            and blur_flag.lower() == "auto"
        )
        while True:
            if is_ocr_auto:
                console.print(
                    "  [bold]Choose action:[/bold] "
                    "[green][A]pprove[/green] | "
                    "[yellow][E]dit[/yellow] (edit regions JSON) | "
                    "[magenta][R]e-detect[/magenta] (re-run OCR) | "
                    "[red][S]kip[/red] (skip blur)"
                )
            else:
                console.print(
                    "  [bold]Choose action:[/bold] "
                    "[green][A]pprove[/green] | "
                    "[yellow][E]dit[/yellow] (edit regions JSON) | "
                    "[red][S]kip[/red] (skip blur)"
                )

            try:
                choice = input("  > ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                choice = "s"

            if choice in ("a", "approve", ""):
                logger.info("  ✅ Blur regions approved.")
                break

            elif choice in ("e", "edit"):
                editor = config.human_review.editor or os.environ.get("EDITOR", "vi")
                logger.info(f"  Opening {regions_path.name} in {editor}...")
                try:
                    subprocess.run([editor, str(regions_path)], check=True)
                except (subprocess.CalledProcessError, FileNotFoundError) as e:
                    logger.warning(f"  Editor failed: {e}. Please edit manually.")
                    console.print(f"  Edit file manually: [cyan]{regions_path}[/cyan]")
                    input("  Press Enter when done editing...")

                # Re-generate preview after edit
                with open(regions_path) as f:
                    data = json.load(f)
                raw_regions = data.get("regions", [])
                _display_regions_table(raw_regions, frame_w, frame_h)

                preview_paths = _generate_preview_frames(
                    video_path, output_dir, raw_regions, frame_w, frame_h, duration
                )
                if preview_paths and config.human_review.auto_open_preview:
                    _open_preview(preview_paths[0])

                console.print()
                continue

            elif choice in ("r", "re-detect") and is_ocr_auto:
                logger.info("  🔄 Re-running OCR detection...")
                regions_path.unlink(missing_ok=True)
                from src.steps.step6_blur import _resolve_blur_regions
                _resolve_blur_regions("auto", output_dir, config)

                if regions_path.exists():
                    with open(regions_path) as f:
                        data = json.load(f)
                    raw_regions = data.get("regions", [])
                    _display_regions_table(raw_regions, frame_w, frame_h)

                    preview_paths = _generate_preview_frames(
                        video_path, output_dir, raw_regions, frame_w, frame_h, duration
                    )
                    if preview_paths and config.human_review.auto_open_preview:
                        _open_preview(preview_paths[0])
                else:
                    console.print("  [yellow]OCR found no subtitle regions.[/yellow]")

                console.print()
                continue

            elif choice in ("s", "skip"):
                logger.info("  ⏭️  Blur preview skipped — blur will be skipped.")
                # Remove regions file so blur step copies video as-is
                regions_path.unlink(missing_ok=True)
                break

            else:
                valid = "A/E/R/S" if is_ocr_auto else "A/E/S"
                console.print(f"  [red]Invalid choice. Use {valid}.[/red]")
                continue

        return StepResult(
            step_name="blur_preview",
            success=True,
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Blur preview failed: {e}")
        return StepResult(
            step_name="blur_preview",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _display_regions_table(raw_regions: list[dict], frame_w: int, frame_h: int) -> None:
    """Display blur regions as a rich table."""
    table = Table(title="🔲 Blur Regions", show_lines=True)
    table.add_column("#", justify="center", style="cyan", width=3)
    table.add_column("Label", style="white", max_width=20)
    table.add_column("Position (%)", justify="center")
    table.add_column("Size (%)", justify="center")
    table.add_column("Position (px)", justify="center")
    table.add_column("Size (px)", justify="center")
    table.add_column("Time", justify="center")

    for i, r in enumerate(raw_regions):
        px_x = int(r.get("x", 0) / 100 * frame_w)
        px_y = int(r.get("y", 0) / 100 * frame_h)
        px_w = int(r.get("width", 0) / 100 * frame_w)
        px_h = int(r.get("height", 0) / 100 * frame_h)

        table.add_row(
            str(i + 1),
            r.get("label", ""),
            f"({r.get('x', 0)}%, {r.get('y', 0)}%)",
            f"{r.get('width', 0)}% × {r.get('height', 0)}%",
            f"({px_x}, {px_y})",
            f"{px_w} × {px_h}",
            f"{r.get('start', 'all')} – {r.get('end', 'all')}",
        )

    console.print()
    console.print(table)


def _generate_preview_frames(
    video_path: Path,
    output_dir: Path,
    raw_regions: list[dict],
    frame_w: int,
    frame_h: int,
    duration: float,
) -> list[Path]:
    """Extract sample frames and draw blur region overlay rectangles."""
    # Sample at 3 points: 10%, 50%, 90% of duration
    sample_times = [
        duration * 0.1,
        duration * 0.5,
        duration * 0.9,
    ]

    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    preview_paths: list[Path] = []

    try:
        for idx, t in enumerate(sample_times):
            frame_num = int(t * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = cap.read()
            if not ret:
                continue

            # Draw blur region rectangles
            for r in raw_regions:
                x = int(r.get("x", 0) / 100 * frame_w)
                y = int(r.get("y", 0) / 100 * frame_h)
                w = int(r.get("width", 0) / 100 * frame_w)
                h = int(r.get("height", 0) / 100 * frame_h)

                # Semi-transparent red overlay
                overlay = frame.copy()
                cv2.rectangle(overlay, (x, y), (x + w, y + h), (0, 0, 255), -1)
                cv2.addWeighted(overlay, 0.3, frame, 0.7, 0, frame)

                # Red border
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 0, 255), 2)

                # Label
                label = r.get("label", "")
                if label:
                    cv2.putText(
                        frame, label, (x + 5, y + 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2,
                    )

            # Save preview
            preview_path = output_dir / f"blur_preview_{idx + 1}.png"
            cv2.imwrite(str(preview_path), frame)
            preview_paths.append(preview_path)

    finally:
        cap.release()

    return preview_paths


def _open_preview(path: Path) -> None:
    """Auto-open a preview image using the system viewer."""
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.Popen(["open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif system == "Linux":
            subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Windows and others: skip auto-open
    except Exception:
        pass
