"""Step 4b: Review & refine Vietnamese script style before TTS."""

import re
import time
from pathlib import Path

from src.config import AppConfig
from src.models import Segment, StepResult
from src.utils.llm_client import llm_completion
from src.utils.logger import logger
from src.utils.srt_utils import parse_srt, write_srt

# Voice style → writing style instructions
STYLE_PROMPTS: dict[str, str] = {
    "energetic": (
        "Văn phong: SÔI NỔI, NĂNG ĐỘNG.\n"
        "- Dùng câu ngắn, nhịp nhanh, tạo cảm giác hấp dẫn, khẩn cấp.\n"
        "- Ưu tiên động từ mạnh, từ cảm thán (Wow, Ôi, Quá đỉnh, Không thể tin được).\n"
        "- Giọng hào hứng, trẻ trung — như đang kể chuyện thú vị cho bạn bè.\n"
        "- Tránh câu dài, mệnh đề phụ. Mỗi câu là một ý dứt khoát."
    ),
    "clear": (
        "Văn phong: RÕ RÀNG, CHUYÊN NGHIỆP.\n"
        "- Câu mạch lạc, chuẩn ngữ pháp, dễ hiểu.\n"
        "- Ngôn ngữ trung tính, khách quan — như MC thời sự hoặc giảng viên.\n"
        "- Tránh lóng, cảm thán quá mức. Ưu tiên sự chính xác.\n"
        "- Mỗi câu truyền tải một ý rõ ràng, không vòng vo."
    ),
    "dramatic": (
        "Văn phong: KỊCH TÍNH, TRẦM ẤM.\n"
        "- Câu giàu cảm xúc, nhấn mạnh, tạo sức nặng cho mỗi từ.\n"
        "- Dùng từ mạnh mẽ, hình ảnh sống động, gợi cảm xúc sâu.\n"
        "- Nhịp chậm — có thể dùng dấu '...' hoặc câu ngắn đứng riêng để tạo khoảng lặng.\n"
        "- Giọng điệu như người kể chuyện truyền hình, tài liệu lịch sử."
    ),
}

# System prompt with accuracy review (cross-reference Chinese original)
SYSTEM_PROMPT_TEMPLATE = """\
Bạn là biên tập viên song ngữ Trung-Việt chuyên nghiệp, review bản dịch tiếng Việt cho video thuyết minh/lồng tiếng.

Nhiệm vụ: Review bản dịch — kiểm tra ACCURACY + chỉnh văn phong.

{style_instruction}

Quy tắc KIỂM TRA ACCURACY:
- So sánh từng cặp [ZH] và [VI], phát hiện:
  • Dịch sai nghĩa → sửa lại cho đúng
  • Thiếu ý quan trọng → bổ sung
  • Thêm ý không có trong gốc (hallucination) → loại bỏ
  • Thuật ngữ dịch không nhất quán → thống nhất

Quy tắc FORMAT:
- Trả về ĐÚNG số dòng như input, mỗi dòng tương ứng 1 câu gốc.
- ⚠️ Mỗi câu có gợi ý [≤N từ] — BẮT BUỘC giữ trong giới hạn đó (vì phải khớp thời lượng TTS).
- Giữ nguyên số liệu, tên riêng, thuật ngữ chuyên môn.
- CHỈ trả về bản chỉnh sửa, không giải thích thêm.
- Lược bỏ phần gợi ý [≤N từ] và tag [ZH]/[VI] khi trả về kết quả.
- Nếu câu đã tốt (đúng nghĩa + đúng style), giữ nguyên — KHÔNG thay đổi chỉ vì phải thay đổi."""


def review_script(
    srt_path: Path, output_dir: Path, config: AppConfig
) -> StepResult:
    """Review and refine Vietnamese script style before TTS.

    Now cross-references with Chinese original for accuracy checking.
    """
    start_time = time.time()
    output_path = output_dir / "transcript_vi_reviewed.srt"

    try:
        # Skip if disabled
        if not config.review.enabled:
            logger.info("  Review step disabled, skipping.")
            segments = parse_srt(srt_path)
            write_srt(segments, output_path)
            return StepResult(
                step_name="review",
                success=True,
                output_files=[str(output_path)],
                duration_seconds=time.time() - start_time,
            )

        segments = parse_srt(srt_path)
        if not segments:
            logger.warning("  Empty transcript, nothing to review.")
            write_srt([], output_path)
            return StepResult(
                step_name="review",
                success=True,
                output_files=[str(output_path)],
                duration_seconds=time.time() - start_time,
            )

        # Load Chinese original for cross-reference
        zh_path = output_dir / "transcript_zh.srt"
        zh_segments = parse_srt(zh_path) if zh_path.exists() else []

        # Build system prompt with style instruction
        style_instruction = _get_style_instruction(config)
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(style_instruction=style_instruction)

        batch_size = config.review.batch_size
        reviewed_segments: list[Segment] = []

        for batch_start in range(0, len(segments), batch_size):
            batch_end = min(batch_start + batch_size, len(segments))
            vi_batch = segments[batch_start:batch_end]
            zh_batch = zh_segments[batch_start:batch_end] if zh_segments else []

            reviewed_texts = _review_batch(vi_batch, zh_batch, system_prompt, config)

            for seg, reviewed_text in zip(vi_batch, reviewed_texts):
                reviewed_segments.append(
                    Segment(
                        index=seg.index,
                        start=seg.start,
                        end=seg.end,
                        text=reviewed_text,
                    )
                )

            logger.debug(
                f"  Reviewed batch {batch_start + 1}-{batch_end} / {len(segments)}"
            )

        write_srt(reviewed_segments, output_path)
        logger.info(f"  Review complete: {len(reviewed_segments)} segments")

        return StepResult(
            step_name="review",
            success=True,
            output_files=[str(output_path)],
            duration_seconds=time.time() - start_time,
        )

    except Exception as e:
        logger.error(f"Review failed: {e}")
        return StepResult(
            step_name="review",
            success=False,
            duration_seconds=time.time() - start_time,
            error=str(e),
        )


def _get_style_instruction(config: AppConfig) -> str:
    """Get style instruction from config (custom_prompt > style preset > default)."""
    if config.review.custom_prompt:
        return f"Văn phong yêu cầu:\n{config.review.custom_prompt}"

    style = config.review.style or "clear"
    if style in STYLE_PROMPTS:
        return STYLE_PROMPTS[style]

    logger.warning(f"  Unknown review style '{style}', using 'clear' as default.")
    return STYLE_PROMPTS["clear"]


def _review_batch(
    vi_batch: list[Segment],
    zh_batch: list[Segment],
    system_prompt: str,
    config: AppConfig,
) -> list[str]:
    """Review a batch of segments using LLM with Chinese cross-reference."""
    target_rate = config.translation.target_syllable_rate
    lines = []

    for i, seg in enumerate(vi_batch):
        max_words = max(3, int(seg.duration * target_rate))
        zh_text = zh_batch[i].text if i < len(zh_batch) else ""
        if zh_text:
            # Bilingual format for accuracy checking
            lines.append(f"{i + 1}. [ZH] {zh_text} | [VI] {seg.text} [≤{max_words} từ]")
        else:
            lines.append(f"{i + 1}. {seg.text} [≤{max_words} từ]")

    if zh_batch:
        user_msg = (
            f"Review và chỉnh sửa {len(vi_batch)} câu dịch tiếng Việt.\n"
            "Mỗi dòng có bản gốc [ZH] và bản dịch [VI]. "
            "Kiểm tra accuracy + chỉnh văn phong:\n"
            + "\n".join(lines)
        )
    else:
        user_msg = (
            f"Chỉnh sửa văn phong {len(vi_batch)} câu tiếng Việt sau:\n"
            + "\n".join(lines)
        )

    model = config.review.model or config.translation.model

    try:
        response = llm_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            config=config,
            model_override=model,
            purpose="review",
        )

        result_text = response.choices[0].message.content.strip()
        reviewed_lines = _parse_review_response(result_text, len(vi_batch))

        if len(reviewed_lines) == len(vi_batch):
            return reviewed_lines

        logger.warning(
            f"  Line count mismatch: expected {len(vi_batch)}, got {len(reviewed_lines)}"
        )

    except Exception as e:
        logger.error(f"  Review API error: {e}")

    # Fallback: return original text if review fails
    logger.warning("  Review failed for batch, keeping original text.")
    return [seg.text for seg in vi_batch]


def _parse_review_response(text: str, expected_count: int) -> list[str]:
    """Parse the review response, removing numbering prefixes."""
    lines = [line.strip() for line in text.strip().split("\n") if line.strip()]

    cleaned: list[str] = []
    for line in lines:
        cleaned_line = re.sub(r"^\d+[\.\)、]\s*", "", line)
        cleaned.append(cleaned_line)

    return cleaned
