"""Translation quality validation utilities."""

from dataclasses import dataclass, field

from src.models import Segment
from src.utils.logger import logger


@dataclass
class ValidationResult:
    """Result of translation quality validation."""

    is_valid: bool = True
    warnings: list[str] = field(default_factory=list)
    critical_indices: list[int] = field(default_factory=list)  # indices needing retry


def validate_translations(
    source_segments: list[Segment],
    translated_texts: list[str],
    glossary_terms: dict[str, str] | None = None,
) -> ValidationResult:
    """Validate translation quality for a batch of segments.

    Checks:
    1. Residual Chinese characters (untranslated text)
    2. Length ratio (Vietnamese vs Chinese should be 0.3–3.0)
    3. Empty translations
    4. Consecutive duplicates

    Args:
        source_segments: Original Chinese segments.
        translated_texts: Translated Vietnamese texts.
        glossary_terms: Known Chinese→Vietnamese term mappings (excluded from residual check).

    Returns:
        ValidationResult with warnings and critical segment indices.
    """
    result = ValidationResult()
    known_chinese = set(glossary_terms.keys()) if glossary_terms else set()

    for i, (seg, translated) in enumerate(zip(source_segments, translated_texts)):
        # Check empty translation
        if not translated or not translated.strip():
            result.warnings.append(f"Seg {seg.index}: empty translation")
            result.critical_indices.append(i)
            continue

        # Check residual Chinese characters
        residual = _find_residual_chinese(translated, known_chinese)
        if residual:
            result.warnings.append(
                f"Seg {seg.index}: residual Chinese '{residual[:20]}'"
            )
            result.critical_indices.append(i)

        # Check length ratio (Vietnamese words / Chinese characters)
        zh_len = len(seg.text.strip())
        vi_len = len(translated.split())
        if zh_len > 0:
            ratio = vi_len / zh_len
            if ratio > 3.0:
                result.warnings.append(
                    f"Seg {seg.index}: translation {ratio:.1f}x longer than source"
                )
            elif ratio < 0.1:
                result.warnings.append(
                    f"Seg {seg.index}: translation suspiciously short ({vi_len} words for {zh_len} chars)"
                )

    # Check consecutive duplicates
    for i in range(1, len(translated_texts)):
        if (
            translated_texts[i].strip()
            and translated_texts[i].strip() == translated_texts[i - 1].strip()
        ):
            result.warnings.append(
                f"Seg {source_segments[i].index}: duplicate of previous segment"
            )

    if result.critical_indices:
        result.is_valid = False

    return result


def _find_residual_chinese(text: str, known_terms: set[str]) -> str:
    """Find residual Chinese characters in translated text.

    Returns the first Chinese substring found, or empty string if clean.
    Ignores characters that appear in known glossary terms.
    """
    # Remove known Chinese terms from text before checking
    cleaned = text
    for term in known_terms:
        cleaned = cleaned.replace(term, "")

    chinese_chars = []
    for ch in cleaned:
        if _is_cjk_char(ch):
            chinese_chars.append(ch)

    if len(chinese_chars) >= 2:
        return "".join(chinese_chars)
    return ""


def _is_cjk_char(ch: str) -> bool:
    """Check if a character is in the CJK Unified Ideographs range."""
    cp = ord(ch)
    return 0x4E00 <= cp <= 0x9FFF
