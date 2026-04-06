"""Diagnostic tool: check alignment between blur regions and card subtitle regions.

Computes pixel-level overlap/mismatch between the blur region (from blur_regions.json)
and the card subtitle area (from card_subtitle config) for 1/2/3-line subtitle cases.

Usage:
    python -m src.utils.blur_subtitle_diagnostic [--job <job-id>] [--video-width W] [--video-height H]
"""

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from rich.table import Table

from src.config import AppConfig, CardSubtitleConfig, load_config
from src.utils.logger import console, logger


@dataclass
class Region:
    """Pixel-based rectangular region."""
    x: int
    y: int
    w: int
    h: int
    label: str = ""

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def bottom(self) -> int:
        return self.y + self.h


@dataclass
class AlignmentResult:
    """Result of comparing blur region vs subtitle region."""
    blur: Region
    subtitle: Region
    lines: int
    overlap_x: int  # horizontal overlap in pixels
    overlap_y: int  # vertical overlap in pixels
    overflow_top: int  # subtitle pixels above blur (negative = subtitle inside blur)
    overflow_bottom: int  # subtitle pixels below blur
    overflow_left: int  # subtitle pixels left of blur
    overflow_right: int  # subtitle pixels right of blur
    is_aligned: bool


def compute_blur_region(
    blur_data: dict, video_width: int, video_height: int
) -> Region | None:
    """Extract the first subtitle-labeled blur region and convert to pixels."""
    for r in blur_data.get("regions", []):
        label = r.get("label", "").lower()
        if "subtitle" not in label:
            continue

        x = int(r["x"] / 100.0 * video_width)
        y = int(r["y"] / 100.0 * video_height)
        w = int(r["width"] / 100.0 * video_width)
        h = int(r["height"] / 100.0 * video_height)

        return Region(x=x, y=y, w=w, h=h, label=r.get("label", "blur"))

    return None


def compute_card_region(
    card_config: CardSubtitleConfig, video_width: int, video_height: int, line_count: int
) -> Region:
    """Compute the card subtitle region in pixels for a given number of lines."""
    scale = video_width / 720.0

    padding = round(card_config.padding * scale)
    line_height = round(card_config.line_height * scale)

    card_width = round(video_width * card_config.card_width_ratio)
    margin_x = (video_width - card_width) // 2
    y_bot = round(video_height * card_config.bottom_ratio)

    card_height = 2 * padding + line_count * line_height
    y_top = y_bot - card_height

    return Region(
        x=margin_x, y=y_top, w=card_width, h=card_height,
        label=f"card ({line_count} line{'s' if line_count > 1 else ''})"
    )


def check_alignment(blur: Region, subtitle: Region, tolerance: int = 4) -> AlignmentResult:
    """Compare blur region with subtitle region and compute mismatch."""
    # Overflow: how many pixels the subtitle extends beyond the blur region
    overflow_top = max(0, blur.y - subtitle.y)
    overflow_bottom = max(0, subtitle.bottom - blur.bottom)
    overflow_left = max(0, blur.x - subtitle.x)
    overflow_right = max(0, subtitle.right - blur.right)

    # Overlap area
    ox = max(0, min(blur.right, subtitle.right) - max(blur.x, subtitle.x))
    oy = max(0, min(blur.bottom, subtitle.bottom) - max(blur.y, subtitle.y))

    is_aligned = (
        overflow_top <= tolerance
        and overflow_bottom <= tolerance
        and overflow_left <= tolerance
        and overflow_right <= tolerance
    )

    return AlignmentResult(
        blur=blur,
        subtitle=subtitle,
        lines=0,  # set by caller
        overlap_x=ox,
        overlap_y=oy,
        overflow_top=overflow_top,
        overflow_bottom=overflow_bottom,
        overflow_left=overflow_left,
        overflow_right=overflow_right,
        is_aligned=is_aligned,
    )


def run_diagnostic(
    blur_data: dict,
    config: AppConfig,
    video_width: int,
    video_height: int,
) -> list[AlignmentResult]:
    """Run full diagnostic for 1/2/3-line subtitle cases."""
    blur_region = compute_blur_region(blur_data, video_width, video_height)
    if blur_region is None:
        console.print("[yellow]⚠ No subtitle-labeled blur region found in blur_regions.json[/yellow]")
        return []

    results: list[AlignmentResult] = []
    for lines in (1, 2, 3):
        card = compute_card_region(config.card_subtitle, video_width, video_height, lines)
        result = check_alignment(blur_region, card)
        result.lines = lines
        results.append(result)

    return results


def display_results(
    results: list[AlignmentResult], video_width: int, video_height: int
) -> None:
    """Display diagnostic results as rich tables."""
    if not results:
        return

    blur = results[0].blur
    console.print()
    console.print(f"[bold]Video:[/bold] {video_width}×{video_height}px")
    console.print(
        f"[bold]Blur region:[/bold] ({blur.x}, {blur.y}) → ({blur.right}, {blur.bottom}) "
        f"= {blur.w}×{blur.h}px  [{blur.label}]"
    )
    console.print()

    # Comparison table
    table = Table(title="Blur vs Card Subtitle Alignment", show_lines=True)
    table.add_column("Lines", justify="center", style="cyan", width=6)
    table.add_column("Card Region (px)", justify="center")
    table.add_column("Card Size (px)", justify="center")
    table.add_column("↑ Overflow Top", justify="center")
    table.add_column("↓ Overflow Bot", justify="center")
    table.add_column("← Overflow L", justify="center")
    table.add_column("→ Overflow R", justify="center")
    table.add_column("Status", justify="center")

    for r in results:
        status = "[green]✅ OK[/green]" if r.is_aligned else "[red]❌ MISMATCH[/red]"

        def _fmt_overflow(val: int) -> str:
            if val == 0:
                return "[green]0[/green]"
            return f"[red]+{val}px[/red]"

        table.add_row(
            str(r.lines),
            f"({r.subtitle.x}, {r.subtitle.y})→({r.subtitle.right}, {r.subtitle.bottom})",
            f"{r.subtitle.w}×{r.subtitle.h}",
            _fmt_overflow(r.overflow_top),
            _fmt_overflow(r.overflow_bottom),
            _fmt_overflow(r.overflow_left),
            _fmt_overflow(r.overflow_right),
            status,
        )

    console.print(table)

    # Summary
    any_mismatch = any(not r.is_aligned for r in results)
    if any_mismatch:
        console.print()
        console.print("[bold red]⚠ Mismatch detected![/bold red]")
        console.print(
            "  Card subtitle extends beyond blur region. "
            "Original Chinese subtitles may be visible outside the blurred area."
        )

        # Suggest fix: calculate required blur height
        worst = max(results, key=lambda r: r.overflow_top)
        if worst.overflow_top > 0:
            needed_height_pct = (blur.h + worst.overflow_top) / video_height * 100
            needed_y_pct = (blur.y - worst.overflow_top) / video_height * 100
            console.print()
            console.print("[bold]Suggested blur_regions.json fix:[/bold]")
            console.print(f'  "y": {needed_y_pct:.1f},  "height": {needed_height_pct:.1f}')
            console.print(f"  (covers worst case: {worst.lines}-line subtitle)")
    else:
        console.print()
        console.print("[bold green]✅ All cases aligned within tolerance[/bold green]")

    console.print()


def check_compose_alignment(
    video_path: "Path",
    output_dir: "Path",
    config: AppConfig,
) -> None:
    """Pipeline integration: log warning if blur region doesn't cover card subtitle.

    Called from step7_compose before rendering. Non-blocking — only logs warnings.
    """
    if config.output.subtitle_style != "card":
        return

    regions_path = output_dir / config.blur.regions_file
    if not regions_path.exists():
        return

    try:
        from src.utils.ffmpeg_utils import get_video_info

        with open(regions_path) as f:
            blur_data = json.load(f)

        video_info = get_video_info(video_path)
        video_width = video_info["width"]
        video_height = video_info["height"]

        results = run_diagnostic(blur_data, config, video_width, video_height)
        mismatched = [r for r in results if not r.is_aligned]

        if mismatched:
            worst = max(mismatched, key=lambda r: r.overflow_top)
            logger.warning(
                f"  ⚠ Blur/subtitle mismatch: card subtitle ({worst.lines}L) "
                f"overflows blur region by {worst.overflow_top}px on top. "
                f"Chinese text may be visible above the blurred area."
            )
    except Exception:
        pass  # diagnostic failure should never block the pipeline


def compute_blur_region_from_card_config(
    card_config: CardSubtitleConfig,
    max_lines: int = 3,
    margin_pct: float = 1.0,
) -> dict:
    """Compute blur_regions.json values that fully cover the card subtitle area.

    Uses percentage-based coordinates (matching blur_regions.json format).
    Calculates from the 720×1280 base resolution and converts to percentages.

    Args:
        card_config: Card subtitle configuration.
        max_lines: Maximum expected subtitle lines (default: 3).
        margin_pct: Extra margin in percentage points above the card (default: 1.0).

    Returns:
        Dict with x, y, width, height (percentages) suitable for blur_regions.json.
    """
    base_w, base_h = 720, 1280
    scale = 1.0  # base resolution

    padding = round(card_config.padding * scale)
    line_height = round(card_config.line_height * scale)

    card_width = round(base_w * card_config.card_width_ratio)
    margin_x = (base_w - card_width) // 2
    y_bot = round(base_h * card_config.bottom_ratio)

    card_height = 2 * padding + max_lines * line_height
    y_top = y_bot - card_height

    # Convert to percentages with margin
    x_pct = margin_x / base_w * 100
    width_pct = card_width / base_w * 100
    y_pct = max(0, y_top / base_h * 100 - margin_pct)
    bottom_pct = y_bot / base_h * 100
    height_pct = bottom_pct - y_pct

    return {
        "x": round(x_pct, 1),
        "y": round(y_pct, 1),
        "width": round(width_pct, 1),
        "height": round(height_pct, 1),
        "start": "all",
        "end": "all",
        "label": "bottom subtitle",
    }


def main() -> None:
    """CLI entry point for standalone diagnostic."""
    parser = argparse.ArgumentParser(
        description="Check alignment between blur regions and card subtitle regions"
    )
    parser.add_argument(
        "--job", type=str, default=None,
        help="Job ID (reads blur_regions.json and video info from temp/<job-id>/)"
    )
    parser.add_argument("--video-width", type=int, default=None)
    parser.add_argument("--video-height", type=int, default=None)
    parser.add_argument(
        "--blur-regions", type=str, default=None,
        help="Path to blur_regions.json (default: project root or job dir)"
    )
    parser.add_argument(
        "--config", type=str, default=None,
        help="Path to config.yaml"
    )
    args = parser.parse_args()

    # Load config
    config_path = Path(args.config) if args.config else None
    config = load_config(config_path)

    # Resolve blur regions file
    if args.blur_regions:
        blur_path = Path(args.blur_regions)
    elif args.job:
        blur_path = Path("temp") / args.job / config.blur.regions_file
    else:
        blur_path = Path(config.blur.regions_file)

    if not blur_path.exists():
        console.print(f"[red]Error: blur regions file not found: {blur_path}[/red]")
        sys.exit(1)

    with open(blur_path) as f:
        blur_data = json.load(f)

    # Resolve video dimensions
    video_width = args.video_width
    video_height = args.video_height

    if video_width is None or video_height is None:
        # Try to get from job's video file
        if args.job:
            from src.utils.ffmpeg_utils import get_video_info
            video_path = Path("temp") / args.job / "video_only.mp4"
            if video_path.exists():
                info = get_video_info(video_path)
                video_width = video_width or info["width"]
                video_height = video_height or info["height"]

        if video_width is None or video_height is None:
            # Default to common portrait video
            video_width = video_width or 720
            video_height = video_height or 1280
            console.print(
                f"[yellow]Using default video size: {video_width}×{video_height} "
                f"(use --video-width/--video-height or --job to auto-detect)[/yellow]"
            )

    # Run diagnostic
    results = run_diagnostic(blur_data, config, video_width, video_height)
    display_results(results, video_width, video_height)


if __name__ == "__main__":
    main()
