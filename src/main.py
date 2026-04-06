"""CLI entry point for the video dub pipeline."""

import argparse
import sys
from pathlib import Path

from src.cli_args import add_all_flag_groups, add_common_args, apply_cli_overrides
from src.config import load_config, validate_config, VOICE_STYLE_PRESETS, apply_voice_style
from src.pipeline import Pipeline, ALL_STEPS
from src.utils.logger import logger, setup_logger


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="video-dub",
        description="Chinese → Vietnamese video dubbing pipeline",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Run command
    run_parser = subparsers.add_parser("run", help="Run the full pipeline")
    run_parser.add_argument("url", help="Video URL to download and process")
    run_parser.add_argument(
        "--step", choices=ALL_STEPS, help="Run only this step (debug)"
    )
    run_parser.add_argument(
        "--from-step", choices=ALL_STEPS, help="Start from this step"
    )
    run_parser.add_argument(
        "--output", type=Path, default=None, help="Output directory"
    )
    run_parser.add_argument(
        "--dry-run", action="store_true", help="Show plan without executing"
    )
    add_common_args(run_parser)
    add_all_flag_groups(run_parser)

    # Resume command
    resume_parser = subparsers.add_parser("resume", help="Resume a pipeline from checkpoint")
    resume_parser.add_argument("--job", required=True, help="Job ID to resume")
    add_common_args(resume_parser)
    add_all_flag_groups(resume_parser)

    # Config command
    config_parser = subparsers.add_parser("config", help="Show configuration")
    config_parser.add_argument(
        "--show", action="store_true", help="Display current configuration"
    )
    config_parser.add_argument(
        "--config", type=Path, default=None, help="Path to config.yaml"
    )

    # Blur-init command
    blur_parser = subparsers.add_parser(
        "blur-init", help="Generate a template blur_regions.json file"
    )
    blur_parser.add_argument(
        "--job", default=None, help="Job ID — saves template into temp/<job-id>/"
    )
    blur_parser.add_argument(
        "--output", type=Path, default=None,
        help="Output path for blur_regions.json (default: ./blur_regions.json)"
    )

    # OCR-detect command
    ocr_parser = subparsers.add_parser(
        "ocr-detect", help="Auto-detect subtitle regions via OCR (standalone)"
    )
    ocr_parser.add_argument(
        "--video", type=Path, required=True, help="Path to video file"
    )
    ocr_parser.add_argument(
        "--output", type=Path, default=None,
        help="Output path for blur_regions.json (default: ./blur_regions.json)"
    )
    ocr_parser.add_argument(
        "--samples", type=int, default=None,
        help="Number of frames to sample (default: from config)"
    )
    ocr_parser.add_argument(
        "--confidence", type=float, default=None,
        help="Min OCR confidence threshold (default: from config)"
    )
    ocr_parser.add_argument(
        "--config", type=Path, default=None, help="Path to config.yaml"
    )
    ocr_parser.add_argument(
        "--verbose", action="store_true", help="Enable debug logging"
    )

    # Stats command
    stats_parser = subparsers.add_parser("stats", help="View pipeline analytics")
    stats_parser.add_argument(
        "--job", default=None, help="Show detailed metrics for a specific job"
    )
    stats_parser.add_argument(
        "--export", choices=["csv", "json"], default=None,
        help="Export analytics data to file"
    )
    stats_parser.add_argument(
        "--clear", action="store_true", help="Delete all analytics data"
    )
    stats_parser.add_argument(
        "--db-path", type=Path, default=None,
        help="Path to analytics.db (default: from config)"
    )

    # Re-render command
    rerender_parser = subparsers.add_parser(
        "re-render", help="Re-render video with a custom subtitle file"
    )
    rerender_parser.add_argument(
        "--job", required=True, help="Job ID to re-render"
    )
    add_common_args(rerender_parser)
    add_all_flag_groups(rerender_parser)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Setup logging
    if hasattr(args, "verbose") and args.verbose:
        setup_logger(verbose=True)

    # Load config
    config_path = getattr(args, "config", None)
    config = load_config(config_path)

    # Apply voice style preset if specified
    voice_style = getattr(args, "voice_style", None)
    if voice_style:
        apply_voice_style(config, voice_style)
        config.review.style = voice_style
        logger.info(f"Applied voice style: {voice_style}")

    # Apply --skip-review flag
    if getattr(args, "skip_review", False):
        config.review.enabled = False
        logger.info("Script review step disabled (--skip-review)")

    # Apply all CLI overrides (transform, output, subtitle, tts, stt, watermark, bgm, blur, llm, sticker)
    apply_cli_overrides(args, config)

    if args.command == "config":
        _show_config(config)
        return

    if args.command == "blur-init":
        _handle_blur_init(args)
        return

    if args.command == "ocr-detect":
        _handle_ocr_detect(args, config)
        return

    if args.command == "stats":
        from src.commands.stats import run_stats
        if not hasattr(args, "db_path") or args.db_path is None:
            args.db_path = config.analytics.db_path
        run_stats(args)
        return

    if args.command == "run":
        # Validate config
        errors = validate_config(config)
        if errors:
            for err in errors:
                logger.error(f"Config error: {err}")
            sys.exit(1)

        # Validate --skip-tts requires --bgm
        if config.pipeline.skip_tts and not config.pipeline.bgm:
            logger.error("--skip-tts requires --bgm (background music is the only audio source)")
            sys.exit(1)

        if args.dry_run:
            _show_dry_run(args)
            return

        pipeline = Pipeline(config)
        success = pipeline.run(
            url=args.url,
            from_step=args.from_step,
            single_step=args.step,
        )
        sys.exit(0 if success else 1)

    elif args.command == "resume":
        errors = validate_config(config)
        if errors:
            for err in errors:
                logger.error(f"Config error: {err}")
            sys.exit(1)

        # Validate --skip-tts requires --bgm
        if config.pipeline.skip_tts and not config.pipeline.bgm:
            logger.error("--skip-tts requires --bgm (background music is the only audio source)")
            sys.exit(1)

        pipeline = Pipeline(config)
        success = pipeline.resume(args.job)
        sys.exit(0 if success else 1)

    elif args.command == "re-render":
        errors = validate_config(config)
        if errors:
            for err in errors:
                logger.error(f"Config error: {err}")
            sys.exit(1)

        # Validate --subtitle-file is provided
        subtitle_file = getattr(args, "subtitle_file", None) or config.pipeline.subtitle_file
        if not subtitle_file:
            logger.error("re-render requires --subtitle-file")
            sys.exit(1)

        subtitle_path = Path(subtitle_file)
        if not subtitle_path.exists():
            logger.error(f"Subtitle file not found: {subtitle_path}")
            sys.exit(1)

        config.pipeline.subtitle_file = subtitle_file
        pipeline = Pipeline(config)
        success = pipeline.re_render(args.job)
        sys.exit(0 if success else 1)


def _show_config(config) -> None:
    """Display current configuration."""
    from rich.table import Table
    from src.utils.logger import console

    table = Table(title="Video Dub Pipeline Configuration")
    table.add_column("Setting", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("LLM Model", config.llm.model)
    table.add_row("LLM API Base", config.llm.api_base or "(default)")
    table.add_row("LLM Fallback", config.llm.fallback_model or "(none)")
    table.add_row("STT Model", config.stt.model)
    table.add_row("STT Language", config.stt.language)
    table.add_row("STT Device", config.stt.device)
    table.add_row("Translation Model", config.translation.model)
    table.add_row("Translation Batch Size", str(config.translation.batch_size))
    table.add_row("TTS Voice", config.tts.voice)
    table.add_row("TTS Rate", config.tts.rate)
    table.add_row("TTS Pitch", config.tts.pitch)
    table.add_row("TTS Volume", config.tts.volume)
    table.add_row("Blur Strength", str(config.blur.blur_strength))
    table.add_row("Blur Regions File", config.blur.regions_file)
    table.add_row("Output Codec", f"{config.output.video_codec} / {config.output.audio_codec}")
    table.add_row("Subtitle Font", f"{config.output.subtitle_font} {config.output.subtitle_size}px")

    # Transform settings
    t = config.transform
    table.add_row("─── Transforms ───", "")
    table.add_row("Trim In / Out", f"{t.trim_in}s / {t.trim_out}s")
    table.add_row("Zoom", str(t.zoom))
    table.add_row("Flip Horizontal", str(t.flip_horizontal))
    table.add_row("Rotation Max", f"{t.rotation_max}°")
    table.add_row("Border", f"{t.border_width}px ({t.border_color})")
    table.add_row("Brightness Range", f"±{t.brightness_range}")
    table.add_row("Contrast Range", f"±{t.contrast_range}")
    table.add_row("Saturation Range", f"±{t.saturation_range}")
    table.add_row("Noise Strength", str(t.noise_strength))

    console.print(table)


def _show_dry_run(args) -> None:
    """Display what would be executed without actually running."""
    from rich.panel import Panel
    from src.utils.logger import console

    steps_info = "\n".join(
        f"  {i+1}. {step}" for i, step in enumerate(ALL_STEPS)
    )

    console.print(Panel(
        f"[bold]URL:[/bold] {args.url}\n"
        f"[bold]Steps:[/bold]\n{steps_info}\n"
        f"[bold]From step:[/bold] {args.from_step or 'start'}\n"
        f"[bold]Single step:[/bold] {args.step or 'none'}",
        title="Dry Run Plan",
        border_style="blue",
    ))


def _handle_blur_init(args) -> None:
    """Generate a template blur_regions.json file."""
    from src.steps.step6_blur import generate_blur_template

    if args.job:
        output_path = Path("temp") / args.job / "blur_regions.json"
        if not output_path.parent.exists():
            logger.error(f"Job directory not found: {output_path.parent}")
            sys.exit(1)
    elif args.output:
        output_path = args.output
    else:
        output_path = Path("blur_regions.json")

    if output_path.exists():
        logger.warning(f"File already exists: {output_path}")
        sys.exit(1)

    generate_blur_template(output_path)
    logger.info(f"Template created: {output_path}")
    logger.info("Edit the file to define your blur regions, then run the pipeline.")


def _handle_ocr_detect(args, config) -> None:
    """Run standalone OCR detection on a video file."""
    from src.utils.ocr_utils import generate_blur_regions_from_ocr

    video_path = args.video
    if not video_path.exists():
        logger.error(f"Video file not found: {video_path}")
        sys.exit(1)

    output_path = args.output or Path("blur_regions.json")

    sample_count = args.samples or config.blur.ocr_sample_count
    min_confidence = args.confidence or config.blur.ocr_min_confidence

    logger.info(f"Running OCR detection on: {video_path}")
    logger.info(f"  Samples: {sample_count}, Min confidence: {min_confidence}")

    success = generate_blur_regions_from_ocr(
        video_path=video_path,
        output_path=output_path,
        sample_count=sample_count,
        min_confidence=min_confidence,
        min_frame_ratio=config.blur.ocr_min_frame_ratio,
        padding_pct=config.blur.ocr_padding_pct,
    )

    if success:
        logger.info(f"✅ Blur regions saved to: {output_path}")
    else:
        logger.error("❌ No subtitle regions detected. Try adjusting --samples or --confidence.")
        sys.exit(1)


if __name__ == "__main__":
    main()
