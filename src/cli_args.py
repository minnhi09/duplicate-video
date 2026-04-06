"""Shared CLI argument groups for run/resume commands."""

import argparse
from src.config import VOICE_STYLE_PRESETS
from src.pipeline import ALL_STEPS


def add_common_args(parser: argparse.ArgumentParser) -> None:
    """Add common arguments shared by run and resume."""
    parser.add_argument(
        "--config", type=str, default=None, help="Path to config.yaml"
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Enable debug logging"
    )
    parser.add_argument(
        "--blur-regions", default=None,
        help='Blur regions: "auto" (OCR detect), path to JSON file, "default" (use project root file), or "skip" (no blur). Default: skip',
    )
    parser.add_argument(
        "--bgm", default=None,
        help='Background music: path to audio file or filename in bgm/ library. Omit to disable.',
    )
    parser.add_argument(
        "--sticker", default=None,
        help='Sticker overlay: subfolder name in stickers/ library (e.g. "cute"). Omit to disable.',
    )
    parser.add_argument(
        "--voice-style", choices=list(VOICE_STYLE_PRESETS.keys()), default=None,
        help='TTS voice style preset: energetic (fast, lively), clear (calm, professional), dramatic (slow, deep).',
    )
    parser.add_argument(
        "--skip-review", action="store_true",
        help='Skip the script review step.',
    )
    parser.add_argument(
        "--human-review", action="store_true",
        help='Enable human-in-the-loop review (pause for translation review and blur preview).',
    )
    parser.add_argument(
        "--no-human-review", action="store_true",
        help='Disable human-in-the-loop review.',
    )
    parser.add_argument(
        "--subtitle-file", default=None,
        help='Custom subtitle file (ASS or SRT). Skips stt/translate/review, uses this for TTS + compose.',
    )


def add_transform_args(parser: argparse.ArgumentParser) -> None:
    """Add video transform flags."""
    group = parser.add_argument_group("Transform options")
    group.add_argument("--trim-in", type=float, default=None, help="Seconds to cut from video start")
    group.add_argument("--trim-out", type=float, default=None, help="Seconds to cut from video end")
    group.add_argument("--zoom", type=float, default=None, help="Zoom out factor (0.8–1.0, e.g. 0.95)")
    group.add_argument("--flip", action="store_true", help="Mirror video horizontally")
    group.add_argument("--rotate", type=float, default=None, help="Max random rotation degrees (e.g. 2.0)")
    group.add_argument("--border", type=int, default=None, help="Border width in pixels")
    group.add_argument("--border-color", default=None, help='Border color: "random" or hex "#FF0000"')
    group.add_argument("--brightness", type=float, default=None, help="Random brightness delta range (e.g. 0.05)")
    group.add_argument("--contrast", type=float, default=None, help="Random contrast delta range (e.g. 0.1)")
    group.add_argument("--saturation", type=float, default=None, help="Random saturation delta range (e.g. 0.1)")
    group.add_argument("--noise", type=int, default=None, help="Invisible noise strength (0–10)")


def add_output_args(parser: argparse.ArgumentParser) -> None:
    """Add output/video quality flags."""
    group = parser.add_argument_group("Output options")
    group.add_argument("--video-codec", default=None, help="Video codec (e.g. libx264, libx265, h264_videotoolbox)")
    group.add_argument("--video-crf", type=int, default=None, help="Video quality 0–51 (lower = better, default: 23)")
    group.add_argument(
        "--video-preset", default=None,
        choices=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"],
        help="Encoding speed preset (default: medium)",
    )
    group.add_argument("--audio-bitrate", default=None, help="Audio bitrate (e.g. 128k, 192k, 320k)")
    group.add_argument("--hw-accel", default=None, choices=["auto", "true", "false"], help="Hardware acceleration (default: auto)")


def add_subtitle_args(parser: argparse.ArgumentParser) -> None:
    """Add subtitle styling flags."""
    group = parser.add_argument_group("Subtitle options")
    group.add_argument("--subtitle-style", default=None, choices=["default", "card"], help="Subtitle style (default or card)")
    group.add_argument("--subtitle-size", type=int, default=None, help="Subtitle font size")
    group.add_argument("--subtitle-font", default=None, help="Subtitle font name")
    group.add_argument("--subtitle-display", default=None, choices=["word", "segment"], help="Subtitle display mode")


def add_tts_args(parser: argparse.ArgumentParser) -> None:
    """Add TTS control flags."""
    group = parser.add_argument_group("TTS options")
    group.add_argument("--tts-voice", default=None, help='Edge-TTS voice (e.g. vi-VN-HoaiMyNeural, vi-VN-NamMinhNeural)')
    group.add_argument("--tts-rate", default=None, help='TTS speech rate (e.g. "+10%%", "-5%%")')
    group.add_argument("--tts-pitch", default=None, help='TTS pitch (e.g. "+2Hz", "-1Hz")')
    group.add_argument("--tts-volume", default=None, help='TTS volume (e.g. "+10%%", "-5%%")')


def add_stt_args(parser: argparse.ArgumentParser) -> None:
    """Add STT/Whisper flags."""
    group = parser.add_argument_group("STT options")
    group.add_argument(
        "--stt-model", default=None,
        choices=["tiny", "base", "small", "medium", "large-v3"],
        help="Whisper model size (default: from config)",
    )
    group.add_argument("--stt-language", default=None, help="Source language code (default: zh)")
    group.add_argument("--device", default=None, choices=["auto", "cpu", "cuda", "mps"], help="Compute device for STT")


def add_watermark_args(parser: argparse.ArgumentParser) -> None:
    """Add watermark flags."""
    group = parser.add_argument_group("Watermark options")
    group.add_argument("--no-watermark", action="store_true", help="Disable watermark overlay")
    group.add_argument("--watermark-mode", default=None, choices=["static", "moving"], help="Watermark mode")
    group.add_argument("--watermark-opacity", type=float, default=None, help="Watermark opacity (0.0–1.0)")
    group.add_argument(
        "--watermark-position", default=None,
        choices=["top_left", "top_right", "bottom_left", "bottom_right", "center"],
        help="Watermark position",
    )
    group.add_argument("--watermark-logo", default=None, help="Path to logo image file")


def add_bgm_args(parser: argparse.ArgumentParser) -> None:
    """Add BGM fine-tuning flags."""
    group = parser.add_argument_group("BGM options")
    group.add_argument("--bgm-volume", type=float, default=None, help="Background music volume (0.0–1.0)")
    group.add_argument("--bgm-fade-in", type=float, default=None, help="BGM fade-in duration in seconds")
    group.add_argument("--bgm-fade-out", type=float, default=None, help="BGM fade-out duration in seconds")


def add_blur_args(parser: argparse.ArgumentParser) -> None:
    """Add blur flags."""
    group = parser.add_argument_group("Blur options")
    group.add_argument("--blur-strength", type=int, default=None, help="Blur intensity (default: 50)")
    group.add_argument("--blur-mode", default=None, choices=["blur", "subtitle_overlay"], help="Blur mode")
    group.add_argument("--ocr-samples", type=int, default=None, help="Number of frames to sample for OCR detection (default: 9)")
    group.add_argument("--ocr-confidence", type=float, default=None, help="Min OCR confidence threshold (default: 0.5)")


def add_llm_args(parser: argparse.ArgumentParser) -> None:
    """Add LLM/translation flags."""
    group = parser.add_argument_group("LLM options")
    group.add_argument("--llm-model", default=None, help="LLM model (e.g. openai/gpt-4o-mini, anthropic/claude-3-haiku)")
    group.add_argument("--llm-temperature", type=float, default=None, help="LLM temperature (0.0–2.0)")
    group.add_argument("--translation-model", default=None, help="Override LLM model for translation step")
    group.add_argument("--glossary", default=None, help="Path to glossary JSON file for consistent term translation")
    group.add_argument("--no-topic-summary", action="store_true", help="Disable auto topic detection before translation")


def add_sticker_args(parser: argparse.ArgumentParser) -> None:
    """Add sticker fine-tuning flags."""
    group = parser.add_argument_group("Sticker options")
    group.add_argument(
        "--sticker-position", default=None,
        choices=["top_left", "top_right", "bottom_left", "bottom_right", "center"],
        help="Sticker position",
    )
    group.add_argument("--sticker-opacity", type=float, default=None, help="Sticker opacity (0.0–1.0)")
    group.add_argument("--sticker-duration", type=float, default=None, help="Sticker display duration in seconds")


def add_pipeline_args(parser: argparse.ArgumentParser) -> None:
    """Add pipeline control flags."""
    group = parser.add_argument_group("Pipeline options")
    group.add_argument("--parallel", action="store_true", help="Run STT+Blur branches in parallel")
    group.add_argument("--keep-temp", action="store_true", help="Keep temp files after completion")
    group.add_argument("--no-metadata", action="store_true", help="Skip metadata generation step")
    group.add_argument("--skip-tts", action="store_true", help="Skip TTS — subtitle + BGM only (requires --bgm)")
    group.add_argument("--no-thumbnail", action="store_true", help="Skip thumbnail generation")
    group.add_argument("--thumbnail-text", default=None, help="Custom title text on thumbnail (overrides auto-translated)")
    group.add_argument("--no-analytics", action="store_true", help="Disable metrics tracking for this run")


def add_all_flag_groups(parser: argparse.ArgumentParser) -> None:
    """Add all flag groups to a parser (for run/resume reuse)."""
    add_transform_args(parser)
    add_output_args(parser)
    add_subtitle_args(parser)
    add_tts_args(parser)
    add_stt_args(parser)
    add_watermark_args(parser)
    add_bgm_args(parser)
    add_blur_args(parser)
    add_llm_args(parser)
    add_sticker_args(parser)
    add_pipeline_args(parser)


def apply_cli_overrides(args: argparse.Namespace, config) -> None:
    """Apply all CLI flag overrides to config object."""
    _apply_transform_overrides(args, config)
    _apply_output_overrides(args, config)
    _apply_subtitle_overrides(args, config)
    _apply_tts_overrides(args, config)
    _apply_stt_overrides(args, config)
    _apply_watermark_overrides(args, config)
    _apply_bgm_overrides(args, config)
    _apply_blur_overrides(args, config)
    _apply_llm_overrides(args, config)
    _apply_sticker_overrides(args, config)
    _apply_pipeline_overrides(args, config)


def _apply_transform_overrides(args, config) -> None:
    """Apply CLI transform flags as overrides to config."""
    overrides = {
        "trim_in": getattr(args, "trim_in", None),
        "trim_out": getattr(args, "trim_out", None),
        "zoom": getattr(args, "zoom", None),
        "rotation_max": getattr(args, "rotate", None),
        "border_width": getattr(args, "border", None),
        "border_color": getattr(args, "border_color", None),
        "brightness_range": getattr(args, "brightness", None),
        "contrast_range": getattr(args, "contrast", None),
        "saturation_range": getattr(args, "saturation", None),
        "noise_strength": getattr(args, "noise", None),
    }
    for key, value in overrides.items():
        if value is not None:
            setattr(config.transform, key, value)
    if getattr(args, "flip", False):
        config.transform.flip_horizontal = True


def _apply_output_overrides(args, config) -> None:
    _set_if_given(args, config.output, {
        "video_codec": "video_codec",
        "video_crf": "video_crf",
        "video_preset": "video_preset",
        "audio_bitrate": "audio_bitrate",
        "hw_accel": "hw_accel",
    })


def _apply_subtitle_overrides(args, config) -> None:
    _set_if_given(args, config.output, {
        "subtitle_style": "subtitle_style",
        "subtitle_size": "subtitle_size",
        "subtitle_font": "subtitle_font",
        "subtitle_display": "subtitle_display",
    })


def _apply_tts_overrides(args, config) -> None:
    _set_if_given(args, config.tts, {
        "tts_voice": "voice",
        "tts_rate": "rate",
        "tts_pitch": "pitch",
        "tts_volume": "volume",
    })


def _apply_stt_overrides(args, config) -> None:
    _set_if_given(args, config.stt, {
        "stt_model": "model",
        "stt_language": "language",
        "device": "device",
    })


def _apply_watermark_overrides(args, config) -> None:
    if getattr(args, "no_watermark", False):
        config.watermark.enabled = False
    _set_if_given(args, config.watermark, {
        "watermark_mode": "mode",
        "watermark_opacity": "opacity",
        "watermark_position": "position",
        "watermark_logo": "logo_path",
    })


def _apply_bgm_overrides(args, config) -> None:
    _set_if_given(args, config.bgm, {
        "bgm_volume": "volume",
        "bgm_fade_in": "fade_in",
        "bgm_fade_out": "fade_out",
    })


def _apply_blur_overrides(args, config) -> None:
    _set_if_given(args, config.blur, {
        "blur_strength": "blur_strength",
        "blur_mode": "mode",
        "ocr_samples": "ocr_sample_count",
        "ocr_confidence": "ocr_min_confidence",
    })


def _apply_llm_overrides(args, config) -> None:
    _set_if_given(args, config.llm, {
        "llm_model": "model",
        "llm_temperature": "temperature",
    })
    translation_model = getattr(args, "translation_model", None)
    if translation_model is not None:
        config.translation.model = translation_model
    glossary = getattr(args, "glossary", None)
    if glossary is not None:
        config.translation.glossary_path = glossary
    if getattr(args, "no_topic_summary", False):
        config.translation.topic_summary = False


def _apply_sticker_overrides(args, config) -> None:
    _set_if_given(args, config.sticker, {
        "sticker_position": "position",
        "sticker_opacity": "opacity",
        "sticker_duration": "duration",
    })


def _set_if_given(args, target, mapping: dict[str, str]) -> None:
    """Apply CLI args to config fields. mapping: {arg_name: config_field}."""
    for arg_name, config_field in mapping.items():
        value = getattr(args, arg_name, None)
        if value is not None:
            setattr(target, config_field, value)


def _apply_pipeline_overrides(args, config) -> None:
    """Apply pipeline runtime flags to config.pipeline."""
    blur_regions = getattr(args, "blur_regions", None)
    if blur_regions is not None:
        config.pipeline.blur_regions = blur_regions
    bgm = getattr(args, "bgm", None)
    if bgm is not None:
        config.pipeline.bgm = bgm
    sticker = getattr(args, "sticker", None)
    if sticker is not None:
        config.pipeline.sticker = sticker
    if getattr(args, "parallel", False):
        config.pipeline.parallel = True
    if getattr(args, "keep_temp", False):
        config.pipeline.keep_temp = True
    if getattr(args, "no_metadata", False):
        config.pipeline.skip_metadata = True
    if getattr(args, "skip_tts", False):
        config.pipeline.skip_tts = True
    if getattr(args, "no_thumbnail", False):
        config.thumbnail.enabled = False
    thumbnail_text = getattr(args, "thumbnail_text", None)
    if thumbnail_text is not None:
        config.pipeline.thumbnail_text = thumbnail_text
    # Human review flags
    if getattr(args, "human_review", False):
        config.human_review.enabled = True
    if getattr(args, "no_human_review", False):
        config.human_review.enabled = False
    if getattr(args, "no_analytics", False):
        config.analytics.enabled = False
    subtitle_file = getattr(args, "subtitle_file", None)
    if subtitle_file is not None:
        config.pipeline.subtitle_file = subtitle_file
