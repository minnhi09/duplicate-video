"""Centralized LiteLLM wrapper for unified LLM access."""

import os

import litellm

from src.config import AppConfig
from src.utils.logger import logger

# Log token usage after each successful call
litellm.success_callback = ["logger"]

# Module-level metrics collector (set by pipeline)
_current_metrics = None
_current_step = ""


def set_metrics_collector(metrics, step_name: str = "") -> None:
    """Set the active metrics collector for LLM cost tracking."""
    global _current_metrics, _current_step
    _current_metrics = metrics
    _current_step = step_name


def set_current_step(step_name: str) -> None:
    """Update the current step name for LLM call attribution."""
    global _current_step
    _current_step = step_name


def llm_completion(
    messages: list[dict[str, str]],
    config: AppConfig,
    model_override: str | None = None,
    purpose: str = "",
) -> litellm.ModelResponse:
    """Call LLM via LiteLLM with config-driven defaults.

    Args:
        messages: Chat messages (system + user).
        config: Application configuration (reads llm.* settings).
        model_override: Use a specific model instead of config.llm.model.
        purpose: Purpose tag for analytics (e.g. "topic_summary", "batch_translate").

    Returns:
        LiteLLM ModelResponse.
    """
    model = model_override or config.llm.model

    fallbacks = None
    if config.llm.fallback_model:
        fallbacks = [{"model": config.llm.fallback_model}]

    completion_kwargs: dict = {
        "model": model,
        "messages": messages,
        "temperature": config.llm.temperature,
        "num_retries": config.llm.max_retries,
        "timeout": config.llm.timeout,
        "fallbacks": fallbacks,
    }

    api_base = _resolve_api_base(model, config.llm.api_base)
    if api_base:
        completion_kwargs["api_base"] = api_base

    response = litellm.completion(**completion_kwargs)

    # Log token usage
    usage = getattr(response, "usage", None)
    if usage:
        logger.debug(
            f"  LLM usage [{model}]: "
            f"{usage.prompt_tokens}in + {usage.completion_tokens}out "
            f"= {usage.total_tokens} tokens"
        )

        # Record metrics if collector is active
        if _current_metrics is not None:
            _record_metrics(response, model, usage, purpose, config)

    return response


def _record_metrics(response, model: str, usage, purpose: str, config: AppConfig) -> None:
    """Record LLM call metrics (cost + tokens)."""
    try:
        cost_usd = 0.0
        if config.analytics.track_llm_cost:
            try:
                cost_usd = litellm.completion_cost(completion_response=response)
            except Exception:
                pass  # Unknown model pricing — cost stays 0

        _current_metrics.record_llm_call(
            step=_current_step,
            model=model,
            prompt_tokens=usage.prompt_tokens or 0,
            completion_tokens=usage.completion_tokens or 0,
            cost_usd=cost_usd,
            purpose=purpose,
        )
    except Exception:
        pass  # Never break pipeline for analytics


def _resolve_api_base(model: str, configured_api_base: str | None) -> str | None:
    """Resolve OpenAI-compatible API base URL for LiteLLM."""
    if not model.startswith("openai/"):
        return None

    if configured_api_base and configured_api_base.strip():
        return configured_api_base.strip()

    env_api_base = os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_API_BASE")
    if env_api_base and env_api_base.strip():
        return env_api_base.strip()

    return None
