"""Configuration loader and validation."""

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv
import os


@dataclass
class SttConfig:
    model: str = "medium"
    language: str = "zh"
    device: str = "auto"  # auto, cpu, cuda, mps


@dataclass
class LLMConfig:
    model: str = "openai/gpt-4o-mini"
    api_base: str | None = None  # OpenAI-compatible base URL (e.g. MiniMax)
    fallback_model: str | None = None
    temperature: float = 0.3
    max_retries: int = 3
    timeout: int = 60


@dataclass
class TranslationConfig:
    model: str = "openai/gpt-4o-mini"
    batch_size: int = 10
    context_window: int = 2
    length_aware: bool = True
    target_syllable_rate: float = 4.5
    glossary_path: str | None = "glossary.json"  # Path to glossary file (null = disable)
    topic_summary: bool = True  # Auto-detect topic before translating
    max_retries: int = 2  # Retries per batch on validation failure


@dataclass
class TtsConfig:
    voice: str = "vi-VN-HoaiMyNeural"
    rate: str = "+0%"
    pitch: str = "+0Hz"
    volume: str = "+0%"
    max_speed_factor: float = 1.8
    min_speed_factor: float = 0.8
    adaptive_rate: bool = True
    max_tts_rate_boost: str = "+30%"
    overlap_protection: bool = True
    speed_mode: str = "uniform"  # "uniform" (consistent speed) or "adaptive" (per-segment)
    speed_tolerance: float = 0.1  # ±10% deviation from median speed allowed
    max_overlap_seconds: float = 0.3  # max overlap into next segment before trimming


# Voice style presets from .github/edge-tts.md
VOICE_STYLE_PRESETS: dict[str, dict[str, str]] = {
    "energetic": {
        "voice": "vi-VN-HoaiMyNeural",
        "rate": "+20%",
        "pitch": "+3Hz",
        "volume": "+10%",
    },
    "clear": {
        "voice": "vi-VN-NamMinhNeural",
        "rate": "-5%",
        "pitch": "+0Hz",
        "volume": "+5%",
    },
    "dramatic": {
        "voice": "vi-VN-NamMinhNeural",
        "rate": "-20%",
        "pitch": "-4Hz",
        "volume": "+15%",
    },
}


def apply_voice_style(config: "AppConfig", style: str) -> None:
    """Override TTS config with a voice style preset."""
    preset = VOICE_STYLE_PRESETS[style]
    config.tts.voice = preset["voice"]
    config.tts.rate = preset["rate"]
    config.tts.pitch = preset["pitch"]
    config.tts.volume = preset["volume"]


@dataclass
class BlurConfig:
    blur_strength: int = 15
    regions_file: str = "blur_regions.json"  # JSON file with manual blur regions
    mode: str = "blur"  # "blur" (default) or "subtitle_overlay"
    ocr_sample_count: int = 9        # Frames to sample for OCR detection (5-20)
    ocr_min_confidence: float = 0.5  # Min OCR confidence threshold
    ocr_min_frame_ratio: float = 0.3 # Min ratio of frames where text must appear
    ocr_padding_pct: float = 2.0     # Extra padding around detected regions (%)


@dataclass
class WatermarkConfig:
    """Visible watermark overlay settings."""
    enabled: bool = True
    logo_path: str = "logo.png"       # Relative to project root
    mode: str = "static"              # "static" or "moving"
    opacity: float = 0.25             # 0.0 → 1.0
    scale_ratio: float = 0.08         # Logo width = 8% of video width
    position: str = "bottom_right"    # top_left, top_right, bottom_left, bottom_right, center
    padding: int = 15                 # Pixel padding from edges
    speed_x: int = 50                 # Moving mode: horizontal speed (px/s)
    speed_y: int = 30                 # Moving mode: vertical speed (px/s)


@dataclass
class BgmConfig:
    """Background music settings."""
    enabled: bool = False
    volume: float = 0.15          # 0.0 → 1.0 (low to not overpower voiceover)
    tts_volume_boost: float = 1.5 # TTS volume multiplier when mixing with BGM (1.0 = no boost)
    fade_in: float = 2.0          # Fade in duration (seconds)
    fade_out: float = 3.0         # Fade out duration (seconds)
    loop: bool = True             # Loop BGM if shorter than video
    library_dir: str = "bgm"     # Directory containing BGM files


@dataclass
class StickerConfig:
    """Sticker overlay settings."""
    library_dir: str = "stickers"     # Root directory containing sticker subfolders
    duration: float = 5.0             # Display duration per sticker (seconds)
    position: str = "top_right"       # top_left, top_right, bottom_left, bottom_right, center
    scale_ratio: float = 0.12         # Sticker width = 12% of video width
    opacity: float = 0.9              # 0.0 → 1.0
    padding: int = 20                 # Pixel padding from edges
    fade_duration: float = 0.5        # Fade in/out duration per sticker (seconds)


@dataclass
class TransformConfig:
    """Video transform settings for uniqueness (anti-duplicate detection)."""
    trim_in: float = 0.0             # Seconds to cut from start
    trim_out: float = 0.0            # Seconds to cut from end
    zoom: float = 1.0                # Zoom out factor (0.8–1.0, 1.0 = disabled)
    flip_horizontal: bool = False    # Mirror video horizontally
    rotation_max: float = 0.0        # Max random rotation degrees (0 = disabled)
    border_width: int = 0            # Border width in pixels (0 = disabled)
    border_color: str = "random"     # "random" or hex color e.g. "#FF0000"
    brightness_range: float = 0.0    # Random brightness delta range (0.0–0.15, 0 = disabled)
    contrast_range: float = 0.0      # Random contrast delta range (0.0–0.3, 0 = disabled)
    saturation_range: float = 0.0    # Random saturation delta range (0.0–0.3, 0 = disabled)
    noise_strength: int = 0          # Noise level (0–10, 0 = disabled)


@dataclass
class ThumbnailConfig:
    """Auto-generated thumbnail settings."""
    enabled: bool = True
    sample_count: int = 10           # Frames to sample for best selection
    text_overlay: bool = True        # Add title text on thumbnail
    logo_overlay: bool = True        # Add logo watermark on thumbnail
    gradient_overlay: bool = True    # Dark gradient at bottom for text readability
    quality: int = 95                # JPEG quality (1-100)
    platforms: list[str] = field(default_factory=lambda: ["landscape"])


@dataclass
class ReviewConfig:
    """Script review settings — refine Vietnamese text style before TTS."""
    enabled: bool = True              # Enable review step (--skip-review to disable)
    style: str | None = None          # Voice style name (energetic/clear/dramatic), auto from --voice-style
    custom_prompt: str | None = None  # Custom style prompt (overrides style preset)
    model: str | None = None          # Override LLM model for review (default: translation.model)
    batch_size: int = 10              # Segments per LLM call


@dataclass
class CardSubtitleConfig:
    """Card-style subtitle settings (TikTok/Shorts style rounded rect + bold text)."""
    card_width_ratio: float = 0.8   # Card width as fraction of video width
    bottom_ratio: float = 0.85      # Bottom edge Y position as fraction of height
    border_radius: int = 20         # Rounded corner radius (at 720px base width)
    font_size: int = 34             # Font size (at 720px base width)
    padding: int = 16               # Vertical padding inside card
    line_height: int = 44           # Line height (at 720px base width)
    chars_per_line: int = 30        # Max characters per line
    bg_color: str = "&H00FFFFFF"    # White background (ASS &HAABBGGRR)
    text_color: str = "&H00000000"  # Black text (ASS &HAABBGGRR)
    font_name: str = "Arial"


@dataclass
class OutputConfig:
    format: str = "mp4"
    video_codec: str = "libx264"
    video_crf: int = 23
    video_preset: str = "medium"
    audio_codec: str = "aac"
    audio_bitrate: str = "192k"
    subtitle_font: str = "Arial"
    subtitle_size: int = 24
    subtitle_color: str = "&H00FFFFFF"
    subtitle_outline: int = 2
    subtitle_display: str = "word"  # "word" (word-by-word) or "segment" (full segment)
    subtitle_style: str = "default"  # "default" or "card" (card-style rounded rect)
    overlay_bg_color: str = "&H00FFFFFF"  # opaque white (ASS &HAABBGGRR)
    overlay_text_color: str = "&H00000000"  # black text
    hw_accel: str = "auto"  # auto, true, false — VideoToolbox on macOS


@dataclass
class DownloadConfig:
    quality: str = "best"
    format: str = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]"
    proxy: str | None = None


@dataclass
class HumanReviewConfig:
    """Human-in-the-loop review settings."""
    enabled: bool = False              # Master toggle (--human-review to enable)
    translation: bool = True           # Review after translate/review step
    blur: bool = True                  # Preview blur regions before applying
    editor: str | None = None          # Override $EDITOR for editing files
    auto_open_preview: bool = True     # Auto-open preview images (macOS: open, Linux: xdg-open)


@dataclass
class AnalyticsConfig:
    enabled: bool = True
    db_path: str = "analytics.db"
    track_llm_cost: bool = True


@dataclass
class PipelineRuntimeConfig:
    """Runtime pipeline parameters (blur_regions, bgm, sticker, etc.)."""
    blur_regions: str | None = None   # "default", "skip", or path to JSON
    bgm: str | None = None            # path or filename in bgm/ library
    sticker: str | None = None        # subfolder name in stickers/ library
    parallel: bool = False
    keep_temp: bool = False
    skip_metadata: bool = False
    skip_tts: bool = False            # Skip TTS — subtitle + BGM only (requires bgm)
    subtitle_file: str | None = None  # Custom subtitle file (ASS/SRT) — skips stt/translate/review
    thumbnail_text: str | None = None # Custom title text for thumbnail


@dataclass
class AppConfig:
    llm: LLMConfig = field(default_factory=LLMConfig)
    stt: SttConfig = field(default_factory=SttConfig)
    translation: TranslationConfig = field(default_factory=TranslationConfig)
    tts: TtsConfig = field(default_factory=TtsConfig)
    blur: BlurConfig = field(default_factory=BlurConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    download: DownloadConfig = field(default_factory=DownloadConfig)
    watermark: WatermarkConfig = field(default_factory=WatermarkConfig)
    review: ReviewConfig = field(default_factory=ReviewConfig)
    card_subtitle: CardSubtitleConfig = field(default_factory=CardSubtitleConfig)
    bgm: BgmConfig = field(default_factory=BgmConfig)
    sticker: StickerConfig = field(default_factory=StickerConfig)
    transform: TransformConfig = field(default_factory=TransformConfig)
    thumbnail: ThumbnailConfig = field(default_factory=ThumbnailConfig)
    pipeline: PipelineRuntimeConfig = field(default_factory=PipelineRuntimeConfig)
    human_review: HumanReviewConfig = field(default_factory=HumanReviewConfig)
    analytics: AnalyticsConfig = field(default_factory=AnalyticsConfig)


def _merge_dict(target: object, source: dict) -> None:
    """Merge a dict into a dataclass instance."""
    for key, value in source.items():
        if hasattr(target, key):
            current = getattr(target, key)
            if isinstance(value, dict) and hasattr(current, "__dataclass_fields__"):
                _merge_dict(current, value)
            else:
                setattr(target, key, value)


def load_config(config_path: Path | None = None) -> AppConfig:
    """Load config from YAML file and environment variables.

    Priority: env vars > config.yaml > defaults.
    """
    load_dotenv()
    config = AppConfig()

    # Load from YAML
    if config_path is None:
        config_path = Path("config.yaml")
    if config_path.exists():
        with open(config_path) as f:
            data = yaml.safe_load(f) or {}
        _merge_dict(config, data)

    return config


def save_config(config: AppConfig, path: Path) -> None:
    """Serialize AppConfig to a YAML file (config snapshot)."""
    data = dataclasses.asdict(config)
    with open(path, "w") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)


def load_config_from_snapshot(snapshot_path: Path) -> AppConfig:
    """Load AppConfig from a previously saved config snapshot YAML.

    Merges snapshot data onto AppConfig defaults, then loads .env for API keys.
    """
    load_dotenv()
    config = AppConfig()
    if snapshot_path.exists():
        with open(snapshot_path) as f:
            data = yaml.safe_load(f) or {}
        _merge_dict(config, data)
    return config


def validate_config(config: AppConfig) -> list[str]:
    """Validate config and return list of errors (empty if valid)."""
    errors: list[str] = []

    # Check API key for the configured LLM provider
    model = config.llm.model
    _check_provider_key(model, errors)
    if config.translation.model != model:
        _check_provider_key(config.translation.model, errors)

    valid_models = {"tiny", "base", "small", "medium", "large-v3"}
    if config.stt.model not in valid_models:
        errors.append(f"Invalid STT model '{config.stt.model}'. Choose from: {valid_models}")

    if config.stt.device not in ("auto", "cpu", "cuda", "mps"):
        errors.append(f"Invalid STT device '{config.stt.device}'. Choose 'auto', 'cpu', 'cuda', or 'mps'.")

    if config.output.hw_accel not in ("auto", "true", "false"):
        errors.append(f"Invalid output.hw_accel '{config.output.hw_accel}'. Choose 'auto', 'true', or 'false'.")

    if config.blur.mode not in ("blur", "subtitle_overlay"):
        errors.append(f"Invalid blur.mode '{config.blur.mode}'. Choose 'blur' or 'subtitle_overlay'.")

    if config.output.subtitle_display not in ("word", "segment"):
        errors.append(f"Invalid output.subtitle_display '{config.output.subtitle_display}'. Choose 'word' or 'segment'.")

    if config.output.subtitle_style not in ("default", "card"):
        errors.append(f"Invalid output.subtitle_style '{config.output.subtitle_style}'. Choose 'default' or 'card'.")

    if config.watermark.mode not in ("static", "moving"):
        errors.append(f"Invalid watermark.mode '{config.watermark.mode}'. Choose 'static' or 'moving'.")

    if not (0.0 <= config.watermark.opacity <= 1.0):
        errors.append(f"Invalid watermark.opacity '{config.watermark.opacity}'. Must be between 0.0 and 1.0.")

    valid_positions = {"top_left", "top_right", "bottom_left", "bottom_right", "center"}
    if config.watermark.position not in valid_positions:
        errors.append(f"Invalid watermark.position '{config.watermark.position}'. Choose from: {valid_positions}")

    if not (0.0 <= config.bgm.volume <= 1.0):
        errors.append(f"Invalid bgm.volume '{config.bgm.volume}'. Must be between 0.0 and 1.0.")

    if not (0.1 <= config.bgm.tts_volume_boost <= 5.0):
        errors.append(f"Invalid bgm.tts_volume_boost '{config.bgm.tts_volume_boost}'. Must be between 0.1 and 5.0.")

    if config.bgm.fade_in < 0:
        errors.append(f"Invalid bgm.fade_in '{config.bgm.fade_in}'. Must be >= 0.")

    if config.bgm.fade_out < 0:
        errors.append(f"Invalid bgm.fade_out '{config.bgm.fade_out}'. Must be >= 0.")

    if not (0.0 <= config.sticker.opacity <= 1.0):
        errors.append(f"Invalid sticker.opacity '{config.sticker.opacity}'. Must be between 0.0 and 1.0.")

    if config.sticker.position not in valid_positions:
        errors.append(f"Invalid sticker.position '{config.sticker.position}'. Choose from: {valid_positions}")

    if config.sticker.duration <= 0:
        errors.append(f"Invalid sticker.duration '{config.sticker.duration}'. Must be > 0.")

    if config.sticker.fade_duration < 0:
        errors.append(f"Invalid sticker.fade_duration '{config.sticker.fade_duration}'. Must be >= 0.")

    # Transform validation
    t = config.transform
    if t.trim_in < 0:
        errors.append(f"Invalid transform.trim_in '{t.trim_in}'. Must be >= 0.")
    if t.trim_out < 0:
        errors.append(f"Invalid transform.trim_out '{t.trim_out}'. Must be >= 0.")
    if not (0.5 <= t.zoom <= 1.0):
        errors.append(f"Invalid transform.zoom '{t.zoom}'. Must be between 0.5 and 1.0.")
    if not (0.0 <= t.rotation_max <= 5.0):
        errors.append(f"Invalid transform.rotation_max '{t.rotation_max}'. Must be between 0.0 and 5.0.")
    if t.border_width < 0 or t.border_width > 100:
        errors.append(f"Invalid transform.border_width '{t.border_width}'. Must be between 0 and 100.")
    if t.border_color != "random" and not t.border_color.startswith("#"):
        errors.append(f"Invalid transform.border_color '{t.border_color}'. Use 'random' or hex like '#FF0000'.")
    if not (0.0 <= t.brightness_range <= 0.3):
        errors.append(f"Invalid transform.brightness_range '{t.brightness_range}'. Must be between 0.0 and 0.3.")
    if not (0.0 <= t.contrast_range <= 0.5):
        errors.append(f"Invalid transform.contrast_range '{t.contrast_range}'. Must be between 0.0 and 0.5.")
    if not (0.0 <= t.saturation_range <= 0.5):
        errors.append(f"Invalid transform.saturation_range '{t.saturation_range}'. Must be between 0.0 and 0.5.")
    if not (0 <= t.noise_strength <= 10):
        errors.append(f"Invalid transform.noise_strength '{t.noise_strength}'. Must be between 0 and 10.")

    return errors


# Provider prefix → required env var
_PROVIDER_ENV_KEYS = {
    "openai/": "OPENAI_API_KEY",
    "anthropic/": "ANTHROPIC_API_KEY",
    "gemini/": "GEMINI_API_KEY",
    "azure/": "AZURE_API_KEY",
    "cohere/": "COHERE_API_KEY",
    "groq/": "GROQ_API_KEY",
    "mistral/": "MISTRAL_API_KEY",
    "vertex_ai/": "VERTEXAI_PROJECT",
    "bedrock/": "AWS_ACCESS_KEY_ID",
    "huggingface/": "HUGGINGFACE_API_KEY",
}


def _check_provider_key(model: str, errors: list[str]) -> None:
    """Check that the required API key env var is set for the model's provider."""
    for prefix, env_var in _PROVIDER_ENV_KEYS.items():
        if model.startswith(prefix):
            if not os.getenv(env_var):
                errors.append(f"{env_var} is not set (required for model '{model}')")
            return
    # Providers like ollama/ don't need API keys — no error
