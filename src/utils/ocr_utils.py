"""OCR utilities for auto-detecting subtitle regions in video frames.

Uses RapidOCR (ONNX Runtime) to detect Chinese text, clusters detections
by Y-position, and generates blur_regions.json compatible with step6_blur.

Install: pip install -e ".[ocr]"  or  uv pip install rapidocr-onnxruntime
"""

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import cv2

from src.utils.logger import logger


@dataclass
class Detection:
    """A single OCR text detection on one frame."""
    frame_idx: int
    x: int
    y: int
    w: int
    h: int
    text: str
    confidence: float


def _init_ocr_engine():
    """Initialize OCR engine: try RapidOCR first, then PaddleOCR.

    Returns:
        A callable that accepts a numpy image and returns detections.

    Raises:
        ImportError: If no OCR library is installed.
    """
    # Try RapidOCR (lightweight, ONNX-based)
    try:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        logger.debug("  OCR engine: RapidOCR (ONNX Runtime)")

        def _detect(image):
            result, _ = engine(image)
            if result is None:
                return []
            # result: list of [box, text, score]
            detections = []
            for item in result:
                box, text, score = item
                # box: [[x1,y1],[x2,y2],[x3,y3],[x4,y4]]
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                detections.append({
                    "x": int(min(xs)),
                    "y": int(min(ys)),
                    "w": int(max(xs) - min(xs)),
                    "h": int(max(ys) - min(ys)),
                    "text": text,
                    "confidence": float(score),
                })
            return detections

        return _detect
    except ImportError:
        pass

    # Try PaddleOCR fallback
    try:
        import logging as _logging
        for _name in ("ppocr", "paddleocr", "paddle"):
            _logging.getLogger(_name).setLevel(_logging.WARNING)

        from paddleocr import PaddleOCR
        engine = PaddleOCR(lang="ch")
        logger.debug("  OCR engine: PaddleOCR")

        def _detect(image):
            results = list(engine.predict(image))
            detections = []
            for r in results:
                texts = r.get("rec_texts", [])
                scores = r.get("rec_scores", [])
                polys = r.get("dt_polys", [])
                for text, score, poly in zip(texts, scores, polys):
                    xs = [p[0] for p in poly]
                    ys = [p[1] for p in poly]
                    detections.append({
                        "x": int(min(xs)),
                        "y": int(min(ys)),
                        "w": int(max(xs) - min(xs)),
                        "h": int(max(ys) - min(ys)),
                        "text": text,
                        "confidence": float(score),
                    })
            return detections

        return _detect
    except Exception:
        pass

    raise ImportError(
        "No OCR library found. Install one of:\n"
        '  pip install rapidocr-onnxruntime   (recommended, ~50MB)\n'
        '  pip install paddleocr paddlepaddle  (heavier, ~500MB)\n'
        'Or use: pip install -e ".[ocr]"'
    )


# CJK Unified Ideographs range
_CJK_RANGES = [
    (0x4E00, 0x9FFF),    # CJK Unified Ideographs
    (0x3400, 0x4DBF),    # CJK Unified Ideographs Extension A
    (0xF900, 0xFAFF),    # CJK Compatibility Ideographs
]


def _is_chinese_char(ch: str) -> bool:
    """Check if a character is a CJK ideograph."""
    cp = ord(ch)
    return any(start <= cp <= end for start, end in _CJK_RANGES)


def _is_chinese_text(text: str, min_ratio: float = 0.3) -> bool:
    """Check if text contains enough Chinese characters.

    Args:
        text: Text string to check.
        min_ratio: Minimum ratio of Chinese chars to total non-space chars.

    Returns:
        True if text is considered Chinese.
    """
    if not text or not text.strip():
        return False

    non_space = [ch for ch in text if not ch.isspace()]
    if not non_space:
        return False

    chinese_count = sum(1 for ch in non_space if _is_chinese_char(ch))
    return chinese_count / len(non_space) >= min_ratio


def detect_text_regions(
    video_path: Path,
    sample_count: int = 9,
    min_confidence: float = 0.5,
) -> list[Detection]:
    """Sample frames from video and detect Chinese text using OCR.

    Args:
        video_path: Path to the video file.
        sample_count: Number of frames to sample (evenly spaced).
        min_confidence: Minimum OCR confidence to keep a detection.

    Returns:
        List of Detection objects with Chinese text above confidence threshold.
    """
    ocr_detect = _init_ocr_engine()

    cap = cv2.VideoCapture(str(video_path))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

    if total_frames <= 0:
        cap.release()
        logger.warning("  OCR: Could not determine frame count")
        return []

    # Sample at evenly spaced positions (10%, 20%, ..., 90%)
    sample_positions = [
        int(total_frames * (i + 1) / (sample_count + 1))
        for i in range(sample_count)
    ]

    all_detections: list[Detection] = []

    try:
        for idx, frame_pos in enumerate(sample_positions):
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
            ret, frame = cap.read()
            if not ret:
                continue

            raw_dets = ocr_detect(frame)

            for det in raw_dets:
                if det["confidence"] < min_confidence:
                    continue
                if not _is_chinese_text(det["text"]):
                    continue

                all_detections.append(Detection(
                    frame_idx=idx,
                    x=det["x"],
                    y=det["y"],
                    w=det["w"],
                    h=det["h"],
                    text=det["text"],
                    confidence=det["confidence"],
                ))

            logger.debug(
                f"  OCR frame {idx + 1}/{sample_count} "
                f"(pos={frame_pos}): {len(raw_dets)} raw, "
                f"{sum(1 for d in all_detections if d.frame_idx == idx)} Chinese"
            )
    finally:
        cap.release()

    logger.info(
        f"  OCR detection: {len(all_detections)} Chinese text instances "
        f"across {sample_count} frames"
    )
    return all_detections


def _cluster_by_y_position(
    detections: list[Detection],
    frame_h: int,
    tolerance_pct: float = 5.0,
) -> dict[int, list[Detection]]:
    """Group detections by Y-center position.

    Detections with Y-center within tolerance_pct of frame height
    are grouped into the same cluster.

    Args:
        detections: List of OCR detections.
        frame_h: Video frame height in pixels.
        tolerance_pct: Y-center tolerance as percentage of frame height.

    Returns:
        Dict mapping cluster Y-bin to list of detections.
    """
    tolerance_px = int(frame_h * tolerance_pct / 100.0)
    if tolerance_px < 10:
        tolerance_px = 10

    # Sort by Y-center
    sorted_dets = sorted(detections, key=lambda d: d.y + d.h / 2)

    clusters: dict[int, list[Detection]] = defaultdict(list)

    for det in sorted_dets:
        y_center = det.y + det.h // 2

        # Find existing cluster within tolerance
        assigned = False
        for bin_y in list(clusters.keys()):
            if abs(y_center - bin_y) <= tolerance_px:
                clusters[bin_y].append(det)
                assigned = True
                break

        if not assigned:
            clusters[y_center].append(det)

    return dict(clusters)


def _compute_region_bounds(
    cluster: list[Detection],
    frame_w: int,
    frame_h: int,
    padding_pct: float = 2.0,
) -> dict:
    """Compute union bounding box of a cluster and convert to percentages.

    Args:
        cluster: List of detections in the same Y-cluster.
        frame_w: Video frame width in pixels.
        frame_h: Video frame height in pixels.
        padding_pct: Extra padding as percentage of frame dimensions.

    Returns:
        Dict with x, y, width, height (percentages), start, end, label.
    """
    min_x = min(d.x for d in cluster)
    min_y = min(d.y for d in cluster)
    max_x = max(d.x + d.w for d in cluster)
    max_y = max(d.y + d.h for d in cluster)

    # Add padding
    pad_x = int(frame_w * padding_pct / 100.0)
    pad_y = int(frame_h * padding_pct / 100.0)

    min_x = max(0, min_x - pad_x)
    min_y = max(0, min_y - pad_y)
    max_x = min(frame_w, max_x + pad_x)
    max_y = min(frame_h, max_y + pad_y)

    # Convert to percentages
    x_pct = min_x / frame_w * 100
    y_pct = min_y / frame_h * 100
    w_pct = (max_x - min_x) / frame_w * 100
    h_pct = (max_y - min_y) / frame_h * 100

    # Determine label based on Y position
    y_center_pct = (min_y + max_y) / 2 / frame_h * 100
    if y_center_pct > 70:
        label = "bottom subtitle (auto-detected)"
    elif y_center_pct < 30:
        label = "top subtitle (auto-detected)"
    else:
        label = "middle text (auto-detected)"

    return {
        "x": round(x_pct, 1),
        "y": round(y_pct, 1),
        "width": round(w_pct, 1),
        "height": round(h_pct, 1),
        "start": "all",
        "end": "all",
        "label": label,
    }


def cluster_to_blur_regions(
    detections: list[Detection],
    frame_w: int,
    frame_h: int,
    sample_count: int,
    min_frame_ratio: float = 0.3,
    padding_pct: float = 2.0,
) -> list[dict]:
    """Cluster OCR detections into stable blur regions.

    Groups detections by Y-position, filters out transient text (appearing
    in fewer than min_frame_ratio of sampled frames), and computes
    percentage-based bounding boxes.

    Args:
        detections: List of OCR detections from all sampled frames.
        frame_w: Video frame width in pixels.
        frame_h: Video frame height in pixels.
        sample_count: Total number of frames that were sampled.
        min_frame_ratio: Minimum fraction of frames a cluster must appear in.
        padding_pct: Extra padding around detected regions (%).

    Returns:
        List of blur region dicts (percentage-based, blur_regions.json format).
    """
    if not detections:
        return []

    clusters = _cluster_by_y_position(detections, frame_h)
    min_frames = max(1, int(sample_count * min_frame_ratio))

    regions: list[dict] = []

    for bin_y, cluster_dets in sorted(clusters.items()):
        # Count unique frames in this cluster
        unique_frames = len(set(d.frame_idx for d in cluster_dets))

        if unique_frames < min_frames:
            logger.debug(
                f"  OCR cluster Y~{bin_y}: {unique_frames}/{sample_count} frames "
                f"(< {min_frames} required), skipping"
            )
            continue

        region = _compute_region_bounds(cluster_dets, frame_w, frame_h, padding_pct)
        regions.append(region)

        logger.debug(
            f"  OCR cluster Y~{bin_y}: {unique_frames}/{sample_count} frames, "
            f"{len(cluster_dets)} detections → "
            f"region ({region['x']}%, {region['y']}%) "
            f"{region['width']}%×{region['height']}% [{region['label']}]"
        )

    return regions


def generate_blur_regions_from_ocr(
    video_path: Path,
    output_path: Path,
    sample_count: int = 9,
    min_confidence: float = 0.5,
    min_frame_ratio: float = 0.3,
    padding_pct: float = 2.0,
) -> bool:
    """Auto-detect subtitle regions via OCR and write blur_regions.json.

    Orchestrates the full pipeline: detect → filter → cluster → write JSON.

    Args:
        video_path: Path to the video file.
        output_path: Path to write blur_regions.json.
        sample_count: Number of frames to sample for OCR.
        min_confidence: Minimum OCR confidence threshold.
        min_frame_ratio: Minimum frame appearance ratio for stable regions.
        padding_pct: Extra padding around detected regions (%).

    Returns:
        True if regions were detected and written, False if no regions found.
    """
    logger.info(f"  Auto-detecting subtitle regions (sampling {sample_count} frames)...")

    # Step 1: Detect text in sampled frames
    detections = detect_text_regions(video_path, sample_count, min_confidence)

    if not detections:
        logger.warning("  OCR: No Chinese text detected in any sampled frame")
        return False

    # Step 2: Get video dimensions
    cap = cv2.VideoCapture(str(video_path))
    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()

    if frame_w <= 0 or frame_h <= 0:
        logger.error("  OCR: Could not determine video dimensions")
        return False

    # Step 3: Cluster into stable regions
    regions = cluster_to_blur_regions(
        detections, frame_w, frame_h, sample_count,
        min_frame_ratio=min_frame_ratio,
        padding_pct=padding_pct,
    )

    if not regions:
        logger.warning(
            "  OCR: Text detected but no stable subtitle regions found "
            "(text may be transient — appears in too few frames)"
        )
        return False

    # Step 4: Write blur_regions.json
    blur_data = {"regions": regions}
    with open(output_path, "w") as f:
        json.dump(blur_data, f, indent=2, ensure_ascii=False)

    logger.info(
        f"  OCR auto-detected {len(regions)} blur region(s) → {output_path.name}"
    )
    for i, r in enumerate(regions):
        logger.info(
            f"    Region {i + 1}: ({r['x']}%, {r['y']}%) "
            f"{r['width']}%×{r['height']}% [{r['label']}]"
        )

    return True
