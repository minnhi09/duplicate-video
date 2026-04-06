"""Step 4: AI Translation using LiteLLM (supports multiple providers)."""

import re
import time
from pathlib import Path

from src.config import AppConfig
from src.models import Segment, StepResult
from src.utils.glossary import format_glossary_for_prompt, load_glossary, merge_auto_terms
from src.utils.llm_client import llm_completion
from src.utils.logger import logger
from src.utils.srt_utils import parse_srt, write_srt
from src.utils.translation_validator import validate_translations

SYSTEM_PROMPT_BASE = """\
Bạn là dịch giả chuyên nghiệp Trung-Việt. Nhiệm vụ:
- Dịch các câu tiếng Trung sang tiếng Việt tự nhiên, mạch lạc.
- Văn phong tiếng Việt chuẩn, dễ hiểu, phù hợp với video thuyết minh.
- KHÔNG dịch word-by-word. Ưu tiên nghĩa và ngữ cảnh.
- Giữ nguyên số liệu, tên riêng (phiên âm Hán-Việt nếu phù hợp).
- Trả về ĐÚNG số dòng như input, mỗi dòng tương ứng với 1 câu gốc.
- CHỈ trả về bản dịch, không giải thích thêm."""

SYSTEM_PROMPT_LENGTH_AWARE = """\
Bạn là dịch giả chuyên nghiệp Trung-Việt cho video thuyết minh/lồng tiếng. Nhiệm vụ:
- Dịch các câu tiếng Trung sang tiếng Việt tự nhiên, mạch lạc.
- Văn phong tiếng Việt chuẩn, dễ hiểu, phù hợp với video thuyết minh.
- KHÔNG dịch word-by-word. Ưu tiên nghĩa và ngữ cảnh.
- Giữ nguyên số liệu, tên riêng (phiên âm Hán-Việt nếu phù hợp).
- ⚠️ ĐẶC BIỆT QUAN TRỌNG: Bản dịch sẽ được đọc bằng TTS, phải khớp thời lượng gốc.
  Mỗi câu có gợi ý [≤N từ] — BẮT BUỘC dịch trong giới hạn đó.
  Ưu tiên câu ngắn, súc tích. Lược bỏ trợ từ, liên từ thừa, thành phần phụ.
  Ví dụ: "这个方法非常简单而且很有效" → "Cách này đơn giản và hiệu quả" (bỏ "非常/很")
  Ví dụ: "我们需要注意的一个重要问题是" → "Điều cần lưu ý là" (rút gọn mệnh đề)
- Trả về ĐÚNG số dòng như input, mỗi dòng tương ứng với 1 câu gốc.
- CHỈ trả về bản dịch, không giải thích thêm."""

# Category-specific translation instructions
CATEGORY_PROMPTS: dict[str, str] = {
    "beauty": (
        "Chủ đề video: LÀM ĐẸP / MỸ PHẨM.\n"
        "- Dùng thuật ngữ mỹ phẩm/làm đẹp chuẩn tiếng Việt.\n"
        "- Giữ tên brand/sản phẩm gốc (không dịch tên brand).\n"
        "- Văn phong nhẹ nhàng, thân thiện, gần gũi."
    ),
    "tech": (
        "Chủ đề video: CÔNG NGHỆ.\n"
        "- Thuật ngữ công nghệ phổ biến giữ tiếng Anh (AI, app, smartphone, chip).\n"
        "- Thuật ngữ chuyên môn dịch sang tiếng Việt nếu có tương đương.\n"
        "- Văn phong rõ ràng, chính xác."
    ),
    "food": (
        "Chủ đề video: ẨM THỰC.\n"
        "- Tên món ăn Trung Quốc giữ nguyên hoặc phiên âm Hán-Việt, kèm mô tả ngắn nếu lạ.\n"
        "- Nguyên liệu/gia vị dịch sang tên tiếng Việt phổ biến.\n"
        "- Văn phong hấp dẫn, gợi cảm giác."
    ),
    "lifestyle": (
        "Chủ đề video: CUỘC SỐNG / LIFESTYLE.\n"
        "- Văn phong nhẹ nhàng, gần gũi, đời thường.\n"
        "- Dùng ngôn ngữ trẻ trung, hiện đại."
    ),
    "education": (
        "Chủ đề video: GIÁO DỤC / KIẾN THỨC.\n"
        "- Văn phong rõ ràng, chính xác, dễ hiểu.\n"
        "- Thuật ngữ chuyên môn dịch chuẩn."
    ),
}


def translate_transcript(
    srt_path: Path, output_dir: Path, config: AppConfig
) -> StepResult:
    """Translate Chinese SRT to Vietnamese using LiteLLM.

    Enhanced flow:
    1. Generate topic summary (if enabled)
    2. Load glossary terms
    3. Translate in batches with context, glossary, and topic awareness
    4. Validate and retry on failure
    """
    start_time = time.time()
    output_path = output_dir / "transcript_vi.srt"

    try:
        segments = parse_srt(srt_path)
        if not segments:
            logger.warning("  Empty transcript, nothing to translate.")
            write_srt([], output_path)
            return StepResult(
                step_name="translate",
                success=True,
                output_files=[str(output_path)],
                duration_seconds=time.time() - start_time,
            )

        # Phase 1: Generate topic summary
        topic_context = ""
        category = None
        if config.translation.topic_summary:
            topic_context, category = _generate_topic_summary(segments, config)
            if category:
                logger.info(f"  Topic detected: {category}")

        # Phase 2: Load glossary
        glossary = load_glossary(config.translation.glossary_path, category)

        # Phase 3: Translate in batches
        batch_size = config.translation.batch_size
        context_window = config.translation.context_window
        translated_segments: list[Segment] = []

        for batch_start in range(0, len(segments), batch_size):
            batch_end = min(batch_start + batch_size, len(segments))
            batch = segments[batch_start:batch_end]

            prev_context = _get_context(segments, batch_start - context_window, batch_start)
            next_context = _get_context(segments, batch_end, batch_end + context_window)

            translated_texts = _translate_batch_with_retry(
                batch, prev_context, next_context, config,
                topic_context=topic_context,
                category=category,
                glossary=glossary,
            )

            for seg, translated_text in zip(batch, translated_texts):
                translated_segments.append(
                    Segment(
                        index=seg.index,
                        start=seg.start,
                        end=seg.end,
                        text=translated_text,
                    )
                )

            logger.debug(
                f"  Translated batch {batch_start + 1}-{batch_end} / {len(segments)}"
            )

        write_srt(translated_segments, output_path)
        logger.info(f"  Translation complete: {len(translated_segments)} segments")

        return StepResult(
            step_name="translate",
            success=True,
            output_files=[str(output_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Translation failed: {e}")
        return StepResult(
            step_name="translate",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _generate_topic_summary(
    segments: list[Segment], config: AppConfig
) -> tuple[str, str | None]:
    """Analyze full transcript to extract topic, summary, and key terms.

    Returns:
        (topic_context_string, category_name) — category is one of:
        beauty, tech, food, lifestyle, education, or None.
    """
    full_text = "\n".join(seg.text for seg in segments)
    # Truncate to avoid token overflow
    truncated = full_text[:2000]

    prompt = (
        "Phân tích nội dung video tiếng Trung sau và trả về đúng format:\n\n"
        f"{truncated}\n\n"
        "Trả về (KHÔNG giải thích thêm):\n"
        "TOPIC: <1 trong: beauty/tech/food/lifestyle/education/other>\n"
        "SUMMARY: <tóm tắt 1-2 câu nội dung chính bằng tiếng Việt>\n"
        "TERMS: <thuật ngữ quan trọng, format: 中文=tiếng Việt, cách nhau bằng |>"
    )

    try:
        response = llm_completion(
            messages=[
                {"role": "system", "content": "Bạn là chuyên gia phân tích nội dung video."},
                {"role": "user", "content": prompt},
            ],
            config=config,
            model_override=config.translation.model,
            purpose="topic_summary",
        )

        result_text = response.choices[0].message.content.strip()
        return _parse_topic_response(result_text)

    except Exception as e:
        logger.warning(f"  Topic summary failed: {e}, proceeding without context")
        return "", None


def _parse_topic_response(text: str) -> tuple[str, str | None]:
    """Parse topic summary response into context string and category."""
    category = None
    summary = ""
    terms_str = ""

    for line in text.strip().split("\n"):
        line = line.strip()
        if line.upper().startswith("TOPIC:"):
            raw_cat = line.split(":", 1)[1].strip().lower()
            if raw_cat in CATEGORY_PROMPTS:
                category = raw_cat
        elif line.upper().startswith("SUMMARY:"):
            summary = line.split(":", 1)[1].strip()
        elif line.upper().startswith("TERMS:"):
            terms_str = line.split(":", 1)[1].strip()

    # Build context string for injection into translation prompt
    parts = []
    if summary:
        parts.append(f"Nội dung video: {summary}")
    if terms_str:
        # Parse auto-detected terms
        auto_terms = {}
        for pair in terms_str.split("|"):
            pair = pair.strip()
            if "=" in pair:
                zh, vi = pair.split("=", 1)
                auto_terms[zh.strip()] = vi.strip()
        if auto_terms:
            term_lines = [f"  {zh} → {vi}" for zh, vi in auto_terms.items()]
            parts.append("Thuật ngữ phát hiện tự động:\n" + "\n".join(term_lines))

    return "\n".join(parts), category


def _build_system_prompt(
    config: AppConfig,
    topic_context: str = "",
    category: str | None = None,
    glossary: dict[str, str] | None = None,
) -> str:
    """Build the full system prompt with topic, category, and glossary context."""
    if config.translation.length_aware:
        base = SYSTEM_PROMPT_LENGTH_AWARE
    else:
        base = SYSTEM_PROMPT_BASE

    parts = [base]

    # Add topic context
    if topic_context:
        parts.append(f"\n--- Ngữ cảnh video ---\n{topic_context}")

    # Add category-specific instructions
    if category and category in CATEGORY_PROMPTS:
        parts.append(f"\n--- Hướng dẫn chuyên ngành ---\n{CATEGORY_PROMPTS[category]}")

    # Add glossary terms
    if glossary:
        glossary_text = format_glossary_for_prompt(glossary)
        if glossary_text:
            parts.append(f"\n--- Thuật ngữ quy ước ---\n{glossary_text}")

    return "\n".join(parts)


def _get_context(segments: list[Segment], start: int, end: int) -> str:
    """Get context text from a range of segments."""
    start = max(0, start)
    end = min(len(segments), end)
    if start >= end:
        return ""
    return "\n".join(seg.text for seg in segments[start:end])


def _translate_batch_with_retry(
    batch: list[Segment],
    prev_context: str,
    next_context: str,
    config: AppConfig,
    topic_context: str = "",
    category: str | None = None,
    glossary: dict[str, str] | None = None,
) -> list[str]:
    """Translate a batch with validation and smart retry."""
    max_retries = config.translation.max_retries
    feedback = ""

    for attempt in range(max_retries + 1):
        translated_texts = _translate_batch(
            batch, prev_context, next_context, config,
            topic_context=topic_context,
            category=category,
            glossary=glossary,
            feedback=feedback,
        )

        if translated_texts is None:
            break  # API error, skip to fallback

        if len(translated_texts) != len(batch):
            feedback = (
                f"LỖI: Bạn trả về {len(translated_texts)} dòng nhưng cần ĐÚNG {len(batch)} dòng. "
                "Mỗi câu gốc phải có đúng 1 dòng dịch tương ứng. Dịch lại:"
            )
            logger.warning(
                f"  Batch line count mismatch (attempt {attempt + 1}): "
                f"expected {len(batch)}, got {len(translated_texts)}"
            )
            continue

        # Validate translation quality
        validation = validate_translations(batch, translated_texts, glossary)
        if validation.is_valid:
            return translated_texts

        # Log warnings
        for warning in validation.warnings:
            logger.warning(f"  Validation: {warning}")

        if attempt < max_retries:
            # Build feedback for retry
            critical_msgs = [
                w for i, w in enumerate(validation.warnings)
                if any(f"Seg {batch[ci].index}" in w for ci in validation.critical_indices)
            ]
            feedback = (
                "LỖI dịch thuật cần sửa:\n"
                + "\n".join(f"- {m}" for m in critical_msgs[:5])
                + "\nDịch lại toàn bộ batch, sửa các lỗi trên:"
            )
        else:
            # Last attempt — return what we have despite warnings
            logger.warning("  Max retries reached, using last translation despite warnings")
            return translated_texts

    # Fallback: return original text
    logger.error("  Translation failed for batch, using original text.")
    return [seg.text for seg in batch]


def _translate_batch(
    batch: list[Segment],
    prev_context: str,
    next_context: str,
    config: AppConfig,
    topic_context: str = "",
    category: str | None = None,
    glossary: dict[str, str] | None = None,
    feedback: str = "",
) -> list[str] | None:
    """Translate a batch of segments using LiteLLM.

    Returns translated texts or None on API error.
    """
    system_prompt = _build_system_prompt(config, topic_context, category, glossary)

    # Build user prompt
    if config.translation.length_aware:
        lines = []
        for i, seg in enumerate(batch):
            max_words = max(3, int(seg.duration * config.translation.target_syllable_rate))
            lines.append(f"{i + 1}. {seg.text} [≤{max_words} từ]")
    else:
        lines = [f"{i + 1}. {seg.text}" for i, seg in enumerate(batch)]

    user_msg = f"Dịch {len(batch)} câu sau sang tiếng Việt:\n" + "\n".join(lines)

    if prev_context:
        user_msg = f"[Ngữ cảnh trước: {prev_context}]\n\n" + user_msg
    if next_context:
        user_msg += f"\n\n[Ngữ cảnh sau: {next_context}]"
    if feedback:
        user_msg = f"⚠️ {feedback}\n\n" + user_msg

    try:
        response = llm_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            config=config,
            model_override=config.translation.model,
            purpose="batch_translate" if not feedback else "batch_translate_retry",
        )

        result_text = response.choices[0].message.content.strip()
        return _parse_translation_response(result_text, len(batch))

    except Exception as e:
        logger.error(f"  Translation API error: {e}")
        return None


def _parse_translation_response(text: str, expected_count: int) -> list[str]:
    """Parse the translation response, removing numbering prefixes."""
    lines = [line.strip() for line in text.strip().split("\n") if line.strip()]

    # Remove numbering (e.g., "1. ", "1) ", "1、")
    cleaned: list[str] = []
    for line in lines:
        cleaned_line = re.sub(r"^\d+[\.\)、]\s*", "", line)
        cleaned.append(cleaned_line)

    return cleaned
