"""Visual debug tool: render PNG showing blur region vs card subtitle overlap.

Draws colored overlays on a video frame to visualize alignment:
  - Red rectangle: blur region
  - Blue rectangles: card subtitle regions (1/2/3 lines)

Usage:
    python -m src.utils.blur_subtitle_visualizer --job <job-id>
    python -m src.utils.blur_subtitle_visualizer --video <path> --blur-regions <path>
"""

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

from src.config import load_config
from src.utils.blur_subtitle_diagnostic import (
    compute_blur_region,
    compute_card_region,
)
from src.utils.logger import console


def render_debug_frame(
    frame: np.ndarray,
    blur_data: dict,
    config,
    video_width: int,
    video_height: int,
) -> np.ndarray:
    """Draw blur and subtitle regions on a video frame.

    Returns annotated frame (BGR).
    """
    output = frame.copy()

    blur_region = compute_blur_region(blur_data, video_width, video_height)
    if blur_region is None:
        console.print("[yellow]No subtitle blur region found[/yellow]")
        return output

    # Draw blur region — red with transparency
    overlay = output.copy()
    cv2.rectangle(
        overlay,
        (blur_region.x, blur_region.y),
        (blur_region.right, blur_region.bottom),
        (0, 0, 255),  # BGR red
        -1,
    )
    cv2.addWeighted(overlay, 0.3, output, 0.7, 0, output)

    # Blur region border
    cv2.rectangle(
        output,
        (blur_region.x, blur_region.y),
        (blur_region.right, blur_region.bottom),
        (0, 0, 255),
        2,
    )
    cv2.putText(
        output, f"BLUR ({blur_region.w}x{blur_region.h})",
        (blur_region.x + 5, blur_region.y - 8),
        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1,
    )

    # Draw card regions for 1/2/3 lines — blue/green/cyan
    colors = [
        (255, 150, 0),   # blue-ish for 1 line
        (0, 200, 0),     # green for 2 lines
        (200, 200, 0),   # cyan for 3 lines
    ]

    for lines, color in zip((1, 2, 3), colors):
        card = compute_card_region(config.card_subtitle, video_width, video_height, lines)

        # Semi-transparent fill
        overlay = output.copy()
        cv2.rectangle(overlay, (card.x, card.y), (card.right, card.bottom), color, -1)
        cv2.addWeighted(overlay, 0.15, output, 0.85, 0, output)

        # Border
        cv2.rectangle(output, (card.x, card.y), (card.right, card.bottom), color, 2)

        # Label
        label_y = card.y - 8 if lines == 1 else card.y + 15
        cv2.putText(
            output, f"Card {lines}L ({card.w}x{card.h})",
            (card.x + 5, label_y),
            cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1,
        )

    return output


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Render debug PNG showing blur vs subtitle alignment"
    )
    parser.add_argument("--job", type=str, default=None, help="Job ID")
    parser.add_argument("--video", type=str, default=None, help="Path to video file")
    parser.add_argument("--blur-regions", type=str, default=None, help="Path to blur_regions.json")
    parser.add_argument("--config", type=str, default=None, help="Path to config.yaml")
    parser.add_argument("--output", type=str, default=None, help="Output PNG path")
    parser.add_argument(
        "--frame-time", type=float, default=2.0,
        help="Time in seconds to capture frame (default: 2.0)"
    )
    args = parser.parse_args()

    config_path = Path(args.config) if args.config else None
    config = load_config(config_path)

    # Resolve video path
    if args.video:
        video_path = Path(args.video)
    elif args.job:
        video_path = Path("temp") / args.job / "video_only.mp4"
    else:
        console.print("[red]Error: provide --video or --job[/red]")
        sys.exit(1)

    if not video_path.exists():
        console.print(f"[red]Error: video not found: {video_path}[/red]")
        sys.exit(1)

    # Resolve blur regions
    if args.blur_regions:
        blur_path = Path(args.blur_regions)
    elif args.job:
        blur_path = Path("temp") / args.job / config.blur.regions_file
    else:
        blur_path = Path(config.blur.regions_file)

    if not blur_path.exists():
        console.print(f"[red]Error: blur regions not found: {blur_path}[/red]")
        sys.exit(1)

    with open(blur_path) as f:
        blur_data = json.load(f)

    # Capture a frame
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    target_frame = int(args.frame_time * fps)
    cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
    ret, frame = cap.read()
    cap.release()

    if not ret:
        console.print("[red]Error: could not read frame from video[/red]")
        sys.exit(1)

    video_height, video_width = frame.shape[:2]
    console.print(f"[bold]Video:[/bold] {video_width}×{video_height}px, frame at {args.frame_time}s")

    # Render debug overlay
    debug_frame = render_debug_frame(frame, blur_data, config, video_width, video_height)

    # Save output
    if args.output:
        output_path = Path(args.output)
    elif args.job:
        output_path = Path("temp") / args.job / "debug_alignment.png"
    else:
        output_path = Path("debug_alignment.png")

    cv2.imwrite(str(output_path), debug_frame)
    console.print(f"[green]✅ Debug frame saved: {output_path}[/green]")


if __name__ == "__main__":
    main()
