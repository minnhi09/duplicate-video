"""Device detection utilities for GPU acceleration (CUDA, MPS, CPU)."""

import platform
import subprocess
from functools import lru_cache

from src.utils.logger import logger


@lru_cache(maxsize=1)
def detect_device() -> str:
    """Auto-detect the best available compute device.

    Priority: mps (Apple Silicon) > cuda (NVIDIA) > cpu.

    Returns:
        One of: "mps", "cuda", "cpu".
    """
    try:
        import torch

        if torch.backends.mps.is_available():
            return "mps"
        if torch.cuda.is_available():
            return "cuda"
    except ImportError:
        pass

    return "cpu"


def resolve_torch_device(config_device: str) -> str:
    """Resolve a config device string to an actual torch device name.

    Args:
        config_device: One of "auto", "mps", "cuda", "cpu".

    Returns:
        Resolved device string for torch ("mps", "cuda", or "cpu").
    """
    if config_device == "auto":
        device = detect_device()
        logger.debug(f"  Auto-detected device: {device}")
        return device
    return config_device


@lru_cache(maxsize=1)
def is_videotoolbox_available() -> bool:
    """Check if ffmpeg supports VideoToolbox (macOS hardware encoder)."""
    if platform.system() != "Darwin":
        return False

    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=5,
        )
        return "h264_videotoolbox" in result.stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def get_whisper_transcribe_params(device: str) -> dict:
    """Get Whisper transcribe() params optimized for the given device.

    MPS limitations (Apple Silicon):
    - fp16 is broken (NaN logits in sampling, garbage output in argmax)
    - word_timestamps uses float64 DTW alignment, which MPS doesn't support
    - fp32 without word_timestamps works correctly and is ~5.7x faster than CPU

    Returns:
        Dict with fp16 and word_timestamps settings.
    """
    if device == "mps":
        return {"fp16": False, "word_timestamps": False}
    if device == "cuda":
        return {"fp16": True, "word_timestamps": True}
    # cpu
    return {"fp16": False, "word_timestamps": True}


def resolve_video_encoder(config_hw_accel: str, config_codec: str) -> dict:
    """Resolve video encoder settings based on hardware acceleration config.

    Args:
        config_hw_accel: One of "auto", "true", "false".
        config_codec: Default codec from config (e.g. "libx264").

    Returns:
        Dict with keys: codec, extra_args (list of additional ffmpeg args).
    """
    use_hw = False
    if config_hw_accel == "true":
        use_hw = is_videotoolbox_available()
    elif config_hw_accel == "auto":
        use_hw = is_videotoolbox_available()

    if use_hw:
        logger.debug("  Using VideoToolbox hardware encoder")
        return {
            "codec": "h264_videotoolbox",
            "extra_args": ["-b:v", "5M", "-profile:v", "high"],
        }

    return {
        "codec": config_codec,
        "extra_args": [],
    }
