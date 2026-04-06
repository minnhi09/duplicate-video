"""Glossary management for consistent Chinese→Vietnamese translation."""

import json
from pathlib import Path

from src.utils.logger import logger


def load_glossary(
    glossary_path: str | None, category: str | None = None
) -> dict[str, str]:
    """Load glossary terms from JSON file.

    The glossary file has the format:
    {
        "global": {"中文": "tiếng Việt", ...},
        "categories": {
            "beauty": {"面膜": "mặt nạ dưỡng da", ...},
            "tech": {...},
            ...
        }
    }

    Args:
        glossary_path: Path to glossary JSON file (None = return empty).
        category: Video category for category-specific terms (e.g., "beauty").

    Returns:
        Merged dict of Chinese→Vietnamese term mappings.
    """
    if not glossary_path:
        return {}

    path = Path(glossary_path)
    if not path.exists():
        logger.debug(f"  Glossary file not found: {path}")
        return {}

    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"  Failed to load glossary: {e}")
        return {}

    terms: dict[str, str] = {}

    # Load global terms
    if "global" in data and isinstance(data["global"], dict):
        terms.update(data["global"])

    # Load category-specific terms
    if category and "categories" in data:
        cat_terms = data["categories"].get(category, {})
        if isinstance(cat_terms, dict):
            terms.update(cat_terms)

    if terms:
        logger.debug(f"  Loaded {len(terms)} glossary terms (category={category or 'none'})")

    return terms


def format_glossary_for_prompt(terms: dict[str, str], max_terms: int = 30) -> str:
    """Format glossary terms for injection into LLM system prompt.

    Args:
        terms: Chinese→Vietnamese term mappings.
        max_terms: Maximum terms to include (avoid prompt overflow).

    Returns:
        Formatted string for prompt injection, or empty string if no terms.
    """
    if not terms:
        return ""

    selected = dict(list(terms.items())[:max_terms])
    lines = [f"  {zh} → {vi}" for zh, vi in selected.items()]

    return (
        "Thuật ngữ BẮT BUỘC dịch theo quy ước sau:\n"
        + "\n".join(lines)
    )


def merge_auto_terms(
    glossary: dict[str, str], auto_terms: dict[str, str]
) -> dict[str, str]:
    """Merge auto-detected terms with glossary (glossary takes priority)."""
    merged = dict(auto_terms)
    merged.update(glossary)  # glossary overrides auto-detected
    return merged
