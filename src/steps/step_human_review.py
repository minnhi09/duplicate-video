"""Step: Human review of translated script before TTS.

Interactive CLI step that displays a bilingual table (Chinese → Vietnamese)
and lets the user approve, edit, or skip the translation review.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

from rich.table import Table

from src.config import AppConfig
from src.models import StepResult
from src.utils.logger import console, logger
from src.utils.srt_utils import parse_srt


def human_review_translation(
    srt_vi_path: Path, output_dir: Path, config: AppConfig
) -> StepResult:
    """Interactively review Vietnamese translation before TTS.

    Displays a bilingual table and prompts the user to approve, edit, or skip.

    Args:
        srt_vi_path: Path to the Vietnamese SRT (reviewed or translated).
        output_dir: Job directory containing transcript files.
        config: Application configuration.

    Returns:
        StepResult. On approve/edit, output_files = [transcript_vi_human.srt].
    """
    start_time = time.time()
    output_path = output_dir / "transcript_vi_human.srt"

    # Skip if human review is disabled
    if not config.human_review.enabled or not config.human_review.translation:
        logger.info("  Human translation review disabled, skipping.")
        return StepResult(
            step_name="human_review",
            success=True,
            duration_seconds=time.time() - start_time,
        )

    try:
        # Load Vietnamese segments
        vi_segments = parse_srt(srt_vi_path)
        if not vi_segments:
            logger.warning("  Empty Vietnamese transcript, nothing to review.")
            return StepResult(
                step_name="human_review",
                success=True,
                duration_seconds=time.time() - start_time,
            )

        # Load Chinese segments for comparison
        zh_path = output_dir / "transcript_zh.srt"
        zh_segments = parse_srt(zh_path) if zh_path.exists() else []

        # Display bilingual table
        _display_bilingual_table(zh_segments, vi_segments)

        console.print()
        console.print(f"  📄 Vietnamese SRT: [cyan]{srt_vi_path}[/cyan]")
        console.print()

        # Interactive prompt
        while True:
            console.print(
                "  [bold]Choose action:[/bold] "
                "[green][A]pprove[/green] | "
                "[yellow][E]dit[/yellow] (open in editor) | "
                "[red][S]kip[/red] (skip review)"
            )

            try:
                choice = input("  > ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                choice = "s"

            if choice in ("a", "approve", ""):
                # Copy current SRT as human-approved
                import shutil
                shutil.copy2(srt_vi_path, output_path)
                logger.info("  ✅ Translation approved.")
                break

            elif choice in ("e", "edit"):
                # Open in editor
                editor = config.human_review.editor or os.environ.get("EDITOR", "vi")
                logger.info(f"  Opening {srt_vi_path.name} in {editor}...")
                try:
                    subprocess.run([editor, str(srt_vi_path)], check=True)
                except (subprocess.CalledProcessError, FileNotFoundError) as e:
                    logger.warning(f"  Editor failed: {e}. Please edit manually.")
                    console.print(f"  Edit file manually: [cyan]{srt_vi_path}[/cyan]")
                    input("  Press Enter when done editing...")

                # Re-display after edit
                vi_segments = parse_srt(srt_vi_path)
                _display_bilingual_table(zh_segments, vi_segments)
                console.print()
                continue

            elif choice in ("s", "skip"):
                logger.info("  ⏭️  Translation review skipped.")
                return StepResult(
                    step_name="human_review",
                    success=True,
                    duration_seconds=time.time() - start_time,
                )

            else:
                console.print("  [red]Invalid choice. Use A/E/S.[/red]")
                continue

        return StepResult(
            step_name="human_review",
            success=True,
            output_files=[str(output_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Human review failed: {e}")
        return StepResult(
            step_name="human_review",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _display_bilingual_table(zh_segments, vi_segments) -> None:
    """Display a bilingual comparison table using rich."""
    table = Table(
        title="🔍 Translation Review — Chinese → Vietnamese",
        show_lines=True,
        expand=True,
    )
    table.add_column("#", justify="center", style="dim", width=4)
    table.add_column("Time", justify="center", style="cyan", width=13)
    table.add_column("Chinese (gốc)", style="white", ratio=1)
    table.add_column("Vietnamese (dịch)", style="green", ratio=1)

    max_rows = max(len(zh_segments), len(vi_segments))
    for i in range(max_rows):
        zh_text = zh_segments[i].text if i < len(zh_segments) else ""
        vi_text = vi_segments[i].text if i < len(vi_segments) else ""

        if i < len(vi_segments):
            seg = vi_segments[i]
            time_str = f"{_fmt_time(seg.start)}-{_fmt_time(seg.end)}"
        elif i < len(zh_segments):
            seg = zh_segments[i]
            time_str = f"{_fmt_time(seg.start)}-{_fmt_time(seg.end)}"
        else:
            time_str = ""

        table.add_row(str(i + 1), time_str, zh_text, vi_text)

    console.print()
    console.print(table)


def _fmt_time(seconds: float) -> str:
    """Format seconds as M:SS."""
    m = int(seconds) // 60
    s = int(seconds) % 60
    return f"{m}:{s:02d}"
