"""Step 7: Compose final video (blurred video + Vietnamese audio + subtitles)."""

import json
import math
import random
import time
from pathlib import Path

from src.config import AppConfig
from src.models import StepResult
from src.utils.ass_card import generate_card_ass
from src.utils.blur_subtitle_diagnostic import check_compose_alignment
from src.utils.device import resolve_video_encoder
from src.utils.ffmpeg_utils import get_duration, get_video_info, run_ffmpeg
from src.utils.logger import logger
from src.utils.srt_utils import split_srt_to_words


def compose_video(
    video_path: Path,
    audio_path: Path | None,
    srt_path: Path,
    output_dir: Path,
    config: AppConfig,
    bgm: str | None = None,
    sticker: str | None = None,
) -> StepResult:
    """Compose final video with Vietnamese audio and burned-in subtitles.

    Args:
        video_path: Path to the blurred video (or video-only).
        audio_path: Path to the Vietnamese voiceover audio, or None for BGM-only mode.
        srt_path: Path to the Vietnamese SRT file.
        output_dir: Directory to save the final video.
        config: Application configuration.
        bgm: Background music — path to audio file or name in bgm/ library.
        sticker: Sticker overlay — subfolder name in stickers/ library.

    Returns:
        StepResult with output_files = [final.mp4].
    """
    start_time = time.time()
    output_path = output_dir / "final.mp4"

    try:
        # Check blur vs subtitle alignment (warning only)
        check_compose_alignment(video_path, output_dir, config)

        # Custom ASS file: use directly, bypass SRT-based subtitle generation
        if srt_path.suffix.lower() == ".ass":
            ass_escaped = str(srt_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
            subtitle_filter = f"ass='{ass_escaped}'"
            logger.info(f"  Using custom ASS subtitle: {srt_path.name}")
        # Card-style subtitle: generate ASS file with rounded rect background
        elif config.output.subtitle_style == "card":
            subtitle_filter = _build_card_subtitle_filter(
                srt_path, video_path, output_dir, config
            )
        # Choose SRT: word-level or segment-level based on config
        elif config.output.subtitle_display == "word":
            active_srt = split_srt_to_words(srt_path)
            logger.debug(f"  Generated word-level SRT: {active_srt.name}")

            if config.blur.mode == "subtitle_overlay":
                subtitle_filter = _build_overlay_subtitle_filter(
                    active_srt, video_path, output_dir, config
                )
            else:
                subtitle_filter = _build_default_subtitle_filter(active_srt, config)
        else:
            active_srt = srt_path
            logger.debug(f"  Using segment-level SRT: {active_srt.name}")

            if config.blur.mode == "subtitle_overlay":
                subtitle_filter = _build_overlay_subtitle_filter(
                    active_srt, video_path, output_dir, config
                )
            else:
                subtitle_filter = _build_default_subtitle_filter(active_srt, config)

        encoder = resolve_video_encoder(config.output.hw_accel, config.output.video_codec)
        encode_args = ["-c:v", encoder["codec"]] + encoder["extra_args"]
        if encoder["codec"] == config.output.video_codec:
            encode_args += ["-preset", config.output.video_preset, "-crf", str(config.output.video_crf)]

        # Resolve watermark logo
        logo_path = _resolve_watermark_logo(config)

        # Resolve background music
        bgm_path = _resolve_bgm_path(bgm, config) if bgm else None

        # Resolve sticker images
        sticker_schedule = []
        if sticker:
            sticker_images = _resolve_sticker_images(sticker, config)
            if sticker_images:
                vid_dur = get_duration(video_path)
                sticker_schedule = _build_sticker_schedule(sticker_images, vid_dur, config)

        # Build inputs list and track indices
        has_voiceover = audio_path is not None
        inputs = ["-i", str(video_path)]
        next_input_idx = 1

        if has_voiceover:
            inputs += ["-i", str(audio_path)]
            voiceover_input_idx = next_input_idx
            next_input_idx += 1

        logo_input_idx = None
        if logo_path:
            inputs += ["-i", str(logo_path)]
            logo_input_idx = next_input_idx
            next_input_idx += 1

        bgm_input_idx = None
        if bgm_path:
            if config.bgm.loop:
                inputs += ["-stream_loop", "-1"]
            inputs += ["-i", str(bgm_path)]
            bgm_input_idx = next_input_idx
            next_input_idx += 1

        sticker_start_idx = None
        if sticker_schedule:
            sticker_start_idx = next_input_idx
            for img_path, _, _ in sticker_schedule:
                inputs += ["-loop", "1", "-i", str(img_path)]
                next_input_idx += 1

        # Get video info (needed for transforms, watermark, stickers)
        video_info = get_video_info(video_path)
        video_width = video_info["width"]
        video_height = video_info["height"]

        # Build transform filter chain
        transform = _build_transform_filters(config, video_width, video_height)

        # Build video filter chain
        input_label = "[0:v]"
        filter_prefix = ""

        if transform["prefix"]:
            filter_prefix = transform["prefix"] + ";"
            input_label = f"[{transform['output_label']}]"

        inline_tf = transform["inline"]
        if inline_tf:
            inline_tf += ","

        if logo_path:
            wm_filter = _build_watermark_filter(config, video_width, logo_input_idx)
            filter_complex = f"{filter_prefix}{input_label}{inline_tf}{subtitle_filter}[subtitled];{wm_filter}[v]"
            logger.debug(f"  Watermark: mode={config.watermark.mode}, opacity={config.watermark.opacity}, logo={logo_path.name}")
        else:
            filter_complex = f"{filter_prefix}{input_label}{inline_tf}{subtitle_filter}[v]"

        # Add sticker overlay chain
        if sticker_schedule:
            # Rename [v] to [pre_stk] for sticker chaining
            filter_complex = filter_complex.rsplit("[v]", 1)[0] + "[pre_stk]"
            stk_filter = _build_sticker_filter(
                sticker_schedule, video_width, sticker_start_idx, config
            )
            filter_complex += f";{stk_filter}"
            logger.debug(
                f"  Stickers: {len(sticker_schedule)} from '{sticker}/', "
                f"duration={config.sticker.duration}s each, position={config.sticker.position}"
            )

        # Build audio filter chain
        if has_voiceover and bgm_path:
            # Voiceover + BGM mix
            video_duration = get_duration(video_path)
            bgm_audio_filter = _build_bgm_audio_filter(
                bgm_input_idx, video_duration, config
            )
            filter_complex += (
                f";{bgm_audio_filter}"
                f";[{voiceover_input_idx}:a]volume={config.bgm.tts_volume_boost}[tts]"
                f";[tts][bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
            )
            audio_map = ["-map", "[a]"]
            logger.debug(f"  BGM: {bgm_path.name}, volume={config.bgm.volume}, tts_boost={config.bgm.tts_volume_boost}, fade_in={config.bgm.fade_in}s, fade_out={config.bgm.fade_out}s")
        elif not has_voiceover and bgm_path:
            # BGM-only mode (skip-tts)
            video_duration = get_duration(video_path)
            bgm_audio_filter = _build_bgm_audio_filter(
                bgm_input_idx, video_duration, config
            )
            filter_complex += f";{bgm_audio_filter}"
            audio_map = ["-map", "[bgm]"]
            logger.info(f"  BGM-only mode (no voiceover): {bgm_path.name}, volume={config.bgm.volume}")
        elif has_voiceover:
            audio_map = ["-map", f"{voiceover_input_idx}:a"]
        else:
            # No voiceover and no BGM — generate silence
            logger.warning("  No voiceover and no BGM — output will have silent audio")
            audio_map = ["-map", f"{voiceover_input_idx}:a"] if has_voiceover else []

        run_ffmpeg(
            inputs + [
                "-filter_complex", filter_complex,
                "-map", "[v]",
            ] + audio_map + encode_args + [
                "-c:a", config.output.audio_codec,
                "-b:a", config.output.audio_bitrate,
                "-shortest",
                str(output_path),
            ],
            desc="Compose final video",
        )

        logger.info(f"  Final video composed: {output_path.name}")

        return StepResult(
            step_name="compose",
            success=True,
            output_files=[str(output_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Video composition failed: {e}")
        return StepResult(
            step_name="compose",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _build_default_subtitle_filter(srt_path: Path, config: AppConfig) -> str:
    """Build FFmpeg subtitle filter with default bottom-center positioning."""
    font = config.output.subtitle_font
    size = config.output.subtitle_size
    color = config.output.subtitle_color
    outline = config.output.subtitle_outline

    srt_escaped = str(srt_path).replace("\\", "/").replace(":", "\\:")

    return (
        f"subtitles='{srt_escaped}':force_style='"
        f"FontName={font},"
        f"FontSize={size},"
        f"PrimaryColour={color},"
        f"OutlineColour=&H00000000,"
        f"Outline={outline},"
        f"Shadow=1,"
        f"Alignment=2,"
        f"MarginV=30'"
    )


def _build_overlay_subtitle_filter(
    srt_path: Path,
    video_path: Path,
    output_dir: Path,
    config: AppConfig,
) -> str:
    """Build FFmpeg subtitle filter positioned at blur region with opaque white box.

    Reads blur_regions.json to find the region labeled 'subtitle', then calculates
    ASS margins to position the subtitle text at that region's location.
    Falls back to default positioning if no subtitle region is found.
    """
    regions_path = output_dir / config.blur.regions_file

    # Fallback to default if no regions file
    if not regions_path.exists():
        logger.info("  No blur regions file found, using default subtitle position.")
        return _build_default_subtitle_filter(srt_path, config)

    # Find the subtitle region
    subtitle_region = _find_subtitle_region(regions_path)
    if subtitle_region is None:
        logger.info("  No subtitle region found in blur_regions.json, using default position.")
        return _build_default_subtitle_filter(srt_path, config)

    # ASS default script resolution (FFmpeg generates PlayResX=384, PlayResY=288)
    ass_res_x = 384
    ass_res_y = 288

    # Region percentages from blur_regions.json
    region_x_pct = subtitle_region["x"]
    region_y_pct = subtitle_region["y"]
    region_w_pct = subtitle_region["width"]
    region_h_pct = subtitle_region["height"]

    # Convert percentages to ASS script-resolution margins
    margin_l = int(region_x_pct / 100.0 * ass_res_x)
    margin_r = int((100.0 - region_x_pct - region_w_pct) / 100.0 * ass_res_x)
    region_bottom_pct = region_y_pct + region_h_pct
    margin_v = int((100.0 - region_bottom_pct) / 100.0 * ass_res_y)

    font = config.output.subtitle_font
    bg_color = config.output.overlay_bg_color
    text_color = config.output.overlay_text_color

    # Auto-scale font size to fit within the blur region (in ASS script units)
    region_height_script = int(region_h_pct / 100.0 * ass_res_y)
    size = max(10, int(region_height_script * 0.65))
    outline_pad = max(1, size // 4)

    srt_escaped = str(srt_path).replace("\\", "/").replace(":", "\\:")

    logger.debug(
        f"  Subtitle overlay: region y={region_y_pct}%-{region_bottom_pct}%, "
        f"ASS margins L={margin_l} R={margin_r} V={margin_v}, FontSize={size}"
    )

    # BorderStyle=3: opaque box (OutlineColour fills the box, Outline controls padding)
    return (
        f"subtitles='{srt_escaped}':force_style='"
        f"FontName={font},"
        f"FontSize={size},"
        f"PrimaryColour={text_color},"
        f"OutlineColour={bg_color},"
        f"BackColour=&H80000000,"
        f"BorderStyle=3,"
        f"Outline={outline_pad},"
        f"Shadow=0,"
        f"Alignment=2,"
        f"MarginL={margin_l},"
        f"MarginR={margin_r},"
        f"MarginV={margin_v}'"
    )


def _build_card_subtitle_filter(
    srt_path: Path,
    video_path: Path,
    output_dir: Path,
    config: AppConfig,
) -> str:
    """Build FFmpeg ASS filter for card-style subtitles (rounded rect + bold text)."""
    video_info = get_video_info(video_path)
    video_width = video_info["width"]
    video_height = video_info["height"]

    ass_path = generate_card_ass(
        srt_path, video_width, video_height, config.card_subtitle, output_dir=output_dir
    )

    ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    return f"ass='{ass_escaped}'"


def _find_subtitle_region(regions_path: Path) -> dict | None:
    """Find the first blur region with 'subtitle' in its label."""
    with open(regions_path) as f:
        data = json.load(f)

    for region in data.get("regions", []):
        label = region.get("label", "").lower()
        if "subtitle" in label:
            return region

    return None


def _resolve_bgm_path(bgm: str, config: AppConfig) -> Path | None:
    """Resolve background music path from direct path or bgm/ library.

    Returns None if the file cannot be found.
    """
    bgm_path = Path(bgm)

    # Direct path (absolute or relative with directory component)
    if bgm_path.is_absolute() or "/" in bgm or "\\" in bgm:
        if bgm_path.exists():
            return bgm_path
        logger.warning(f"  BGM file not found: {bgm_path}")
        return None

    # Look in bgm/ library directory
    library_path = Path(config.bgm.library_dir) / bgm
    if library_path.exists():
        return library_path

    # Also try as relative path from cwd
    if bgm_path.exists():
        return bgm_path

    logger.warning(f"  BGM file not found: tried '{library_path}' and '{bgm_path}'")
    return None


def _build_bgm_audio_filter(bgm_input_idx: int, video_duration: float, config: AppConfig) -> str:
    """Build FFmpeg audio filter for background music (volume, fade in/out).

    Returns a filter string that produces the [bgm] labeled stream.
    """
    filters = [f"volume={config.bgm.volume}"]

    if config.bgm.fade_in > 0:
        filters.append(f"afade=t=in:d={config.bgm.fade_in}")

    if config.bgm.fade_out > 0:
        fade_out_start = max(0, video_duration - config.bgm.fade_out)
        filters.append(f"afade=t=out:st={fade_out_start:.2f}:d={config.bgm.fade_out}")

    return f"[{bgm_input_idx}:a]{','.join(filters)}[bgm]"


_STICKER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_MAX_STICKER_INPUTS = 20


def _resolve_sticker_images(subfolder: str, config: AppConfig) -> list[Path]:
    """Scan sticker subfolder for images and return shuffled list."""
    sticker_dir = Path(config.sticker.library_dir) / subfolder
    if not sticker_dir.is_dir():
        logger.warning(f"  Sticker directory not found: {sticker_dir}")
        return []

    images = [
        f for f in sticker_dir.iterdir()
        if f.is_file() and f.suffix.lower() in _STICKER_EXTENSIONS
    ]

    if not images:
        logger.warning(f"  No sticker images found in: {sticker_dir}")
        return []

    random.shuffle(images)
    return images


def _build_sticker_schedule(
    sticker_paths: list[Path], video_duration: float, config: AppConfig,
) -> list[tuple[Path, float, float]]:
    """Build a timeline schedule for sticker display.

    Returns list of (image_path, start_time, end_time).
    Cycles through sticker_paths if video is longer than available stickers.
    """
    duration = config.sticker.duration
    num_slots = min(_MAX_STICKER_INPUTS, int(video_duration / duration) + 1)

    schedule = []
    for i in range(num_slots):
        start = i * duration
        end = min(start + duration, video_duration)
        if start >= video_duration:
            break
        path = sticker_paths[i % len(sticker_paths)]
        schedule.append((path, start, end))

    return schedule


def _build_sticker_filter(
    schedule: list[tuple[Path, float, float]],
    video_width: int,
    start_input_idx: int,
    config: AppConfig,
) -> str:
    """Build FFmpeg filter chain for sticker overlays.

    Each sticker is scaled, given opacity, fade in/out on alpha, and overlayed
    with enable='between(t,start,end)'. Chains from [pre_stk] to [v].
    """
    stk = config.sticker
    sticker_width = max(20, int(video_width * stk.scale_ratio))

    position_map = {
        "top_right": f"W-w-{stk.padding}:{stk.padding}",
        "top_left": f"{stk.padding}:{stk.padding}",
        "bottom_right": f"W-w-{stk.padding}:H-h-{stk.padding}",
        "bottom_left": f"{stk.padding}:H-h-{stk.padding}",
        "center": "(W-w)/2:(H-h)/2",
    }
    pos = position_map.get(stk.position, position_map["top_right"])

    filter_parts = []
    prev_label = "pre_stk"

    for i, (path, start, end) in enumerate(schedule):
        input_idx = start_input_idx + i
        prep_label = f"s{i}"

        # Scale + rgba + opacity + alpha fade
        prep_filters = [
            f"scale={sticker_width}:-1",
            "format=rgba",
            f"colorchannelmixer=aa={stk.opacity}",
        ]

        if stk.fade_duration > 0:
            prep_filters.append(
                f"fade=t=in:st={start:.2f}:d={stk.fade_duration}:alpha=1"
            )
            fade_out_start = max(start, end - stk.fade_duration)
            prep_filters.append(
                f"fade=t=out:st={fade_out_start:.2f}:d={stk.fade_duration}:alpha=1"
            )

        prep_chain = ",".join(prep_filters)
        filter_parts.append(f"[{input_idx}:v]{prep_chain}[{prep_label}]")

        # Overlay with time-based enable
        next_label = "v" if i == len(schedule) - 1 else f"stk{i}"
        filter_parts.append(
            f"[{prev_label}][{prep_label}]overlay={pos}"
            f":enable='between(t,{start:.2f},{end:.2f})'[{next_label}]"
        )
        prev_label = next_label

    return ";".join(filter_parts)


def _resolve_watermark_logo(config: AppConfig) -> Path | None:
    """Resolve watermark logo path. Returns None if disabled or file missing."""
    if not config.watermark.enabled:
        return None

    logo_path = Path(config.watermark.logo_path)
    if not logo_path.is_absolute():
        logo_path = Path(".") / logo_path

    if not logo_path.exists():
        logger.warning(f"  Watermark enabled but logo not found: {logo_path}")
        return None

    return logo_path


def _build_watermark_filter(config: AppConfig, video_width: int, logo_input_idx: int = 2) -> str:
    """Build FFmpeg filter string for watermark overlay.

    Expects the subtitled stream labeled [subtitled] as input.
    Outputs the final stream labeled [v].
    """
    wm = config.watermark
    logo_width = max(20, int(video_width * wm.scale_ratio))

    scale_filter = (
        f"[{logo_input_idx}:v]scale={logo_width}:-1,format=rgba,"
        f"colorchannelmixer=aa={wm.opacity}[wm]"
    )

    if wm.mode == "moving":
        overlay_expr = f"overlay='mod(t*{wm.speed_x},W)':'mod(t*{wm.speed_y},H)'"
    else:
        position_map = {
            "bottom_right": f"W-w-{wm.padding}:H-h-{wm.padding}",
            "top_left": f"{wm.padding}:{wm.padding}",
            "top_right": f"W-w-{wm.padding}:{wm.padding}",
            "bottom_left": f"{wm.padding}:H-h-{wm.padding}",
            "center": "(W-w)/2:(H-h)/2",
        }
        pos = position_map.get(wm.position, position_map["bottom_right"])
        overlay_expr = f"overlay={pos}"

    return f"{scale_filter};[subtitled][wm]{overlay_expr}"


def _build_transform_filters(config: AppConfig, video_width: int, video_height: int) -> dict:
    """Build video transform filter components for uniqueness.

    Returns dict with:
        prefix: filter_complex prefix for zoom (empty if no zoom)
        inline: comma-separated simple filters before subtitles
        output_label: stream label after prefix (if prefix is set)
    """
    t = config.transform
    has_any = (
        t.flip_horizontal or t.rotation_max > 0 or t.zoom < 1.0 or
        t.border_width > 0 or t.brightness_range > 0 or t.contrast_range > 0 or
        t.saturation_range > 0 or t.noise_strength > 0
    )
    if not has_any:
        return {"prefix": "", "inline": "", "output_label": ""}

    pre_zoom = []   # Simple filters before zoom
    post_zoom = []  # Simple filters after zoom

    # 1. Flip
    if t.flip_horizontal:
        pre_zoom.append("hflip")
        logger.debug("  Transform: flip horizontal")

    # 2. Rotation (random angle within [-max, +max])
    if t.rotation_max > 0:
        angle_deg = random.uniform(-t.rotation_max, t.rotation_max)
        angle_rad = angle_deg * math.pi / 180
        pre_zoom.append(f"rotate={angle_rad:.6f}:fillcolor=black")
        logger.debug(f"  Transform: rotation={angle_deg:+.2f}°")

    # 3. Zoom handled separately (complex filter with split)

    # 4. Border (scale down + pad to maintain resolution)
    if t.border_width > 0:
        color = t.border_color
        if color == "random":
            color = "#{:06x}".format(random.randint(0, 0xFFFFFF))
        bw = t.border_width
        inner_w = max(2, video_width - 2 * bw)
        inner_h = max(2, video_height - 2 * bw)
        # Ensure even dimensions
        inner_w = inner_w // 2 * 2
        inner_h = inner_h // 2 * 2
        post_zoom.append(f"scale={inner_w}:{inner_h}")
        post_zoom.append(f"pad={video_width}:{video_height}:{bw}:{bw}:{color}")
        logger.debug(f"  Transform: border={bw}px, color={color}")

    # 5. Brightness / Contrast / Saturation (random within range)
    eq_parts = []
    if t.brightness_range > 0:
        b = random.uniform(-t.brightness_range, t.brightness_range)
        eq_parts.append(f"brightness={b:.4f}")
        logger.debug(f"  Transform: brightness={b:+.4f}")
    if t.contrast_range > 0:
        c = 1.0 + random.uniform(-t.contrast_range, t.contrast_range)
        eq_parts.append(f"contrast={c:.4f}")
        logger.debug(f"  Transform: contrast={c:.4f}")
    if t.saturation_range > 0:
        s = 1.0 + random.uniform(-t.saturation_range, t.saturation_range)
        eq_parts.append(f"saturation={s:.4f}")
        logger.debug(f"  Transform: saturation={s:.4f}")
    if eq_parts:
        post_zoom.append(f"eq={':'.join(eq_parts)}")

    # 6. Noise (inherently random per frame)
    if t.noise_strength > 0:
        post_zoom.append(f"noise=alls={t.noise_strength}:allf=t")
        logger.debug(f"  Transform: noise={t.noise_strength}")

    # Assemble result
    if t.zoom < 1.0:
        zoom_filter = _build_zoom_filter(t.zoom, video_width, video_height)
        logger.debug(f"  Transform: zoom={t.zoom} (blurred background)")

        pre_str = ",".join(pre_zoom) if pre_zoom else ""
        post_str = ",".join(post_zoom) if post_zoom else ""

        if pre_str:
            prefix = f"[0:v]{pre_str}[pre_zoom];[pre_zoom]{zoom_filter}[zoomed]"
        else:
            prefix = f"[0:v]{zoom_filter}[zoomed]"

        return {"prefix": prefix, "inline": post_str, "output_label": "zoomed"}
    else:
        all_filters = pre_zoom + post_zoom
        return {"prefix": "", "inline": ",".join(all_filters), "output_label": ""}


def _build_zoom_filter(zoom: float, width: int, height: int) -> str:
    """Build FFmpeg filter for zoom out with blurred background.

    Splits video into blurred background and zoomed-out foreground,
    then overlays the foreground centered on the background.
    """
    zw = int(width * zoom / 2) * 2
    zh = int(height * zoom / 2) * 2

    return (
        f"split[zbg][zfg];"
        f"[zbg]boxblur=25:5[zblur];"
        f"[zfg]scale={zw}:{zh}[zsmall];"
        f"[zblur][zsmall]overlay=(W-w)/2:(H-h)/2"
    )
