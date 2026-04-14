"""
Groq API client wrapper.

Handles structured JSON output with Pydantic validation, exponential backoff
on rate limits, and fallback from the primary model to the 8b instant model.
Validation failures trigger a single correction retry with the error appended.
"""

import asyncio
import json
import logging
from typing import Any, TypeVar

from groq import AsyncGroq, RateLimitError
from pydantic import BaseModel, ValidationError

from app.utils.prompt_registry import PromptRegistry

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

PRIMARY_MODEL = "llama-3.3-70b-versatile"
FALLBACK_MODEL = "llama-3.1-8b-instant"

MAX_RETRIES = 5
BASE_BACKOFF_SECONDS = 5.0


class GroqClient:
    """Async wrapper around the Groq SDK with retry and structured output support."""

    def __init__(self) -> None:
        from app.config import settings
        self._client = AsyncGroq(api_key=settings.groq_api_key)
        self._system_prompt = PromptRegistry.get("system/base_assistant")

    async def complete(
        self,
        prompt: str,
        *,
        model: str = PRIMARY_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.1,
    ) -> str:
        """Send a prompt and return free-form text."""
        return await self._call_with_retry(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            json_mode=False,
        )

    async def complete_structured(
        self,
        prompt: str,
        response_model: type[T],
        *,
        model: str = PRIMARY_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.1,
    ) -> T:
        """
        Send a prompt and return a validated Pydantic model instance.

        Uses Groq JSON mode, then validates against response_model. On validation
        failure, retries once with the error message appended to the prompt.
        """
        raw = await self._call_with_retry(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            json_mode=True,
        )

        try:
            data = json.loads(raw)
            return response_model.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as e:
            logger.warning(f"Structured output validation failed: {e}. Retrying with correction.")
            correction_prompt = (
                f"{prompt}\n\n"
                f"Your previous response failed validation with this error:\n{e}\n\n"
                f"Return only a valid JSON object matching the schema. No explanation."
            )
            raw_retry = await self._call_with_retry(
                prompt=correction_prompt,
                model=model,
                max_tokens=max_tokens,
                temperature=0.0,
                json_mode=True,
            )
            data = json.loads(raw_retry)
            return response_model.model_validate(data)

    async def _call_with_retry(
        self,
        *,
        prompt: str,
        model: str,
        max_tokens: int,
        temperature: float,
        json_mode: bool,
    ) -> str:
        """Call Groq API with exponential backoff on rate limits. Falls back to FALLBACK_MODEL."""
        current_model = model
        last_exc: Exception | None = None

        for attempt in range(MAX_RETRIES):
            try:
                kwargs: dict[str, Any] = {
                    "model": current_model,
                    "messages": [
                        {"role": "system", "content": self._system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                }
                if json_mode:
                    kwargs["response_format"] = {"type": "json_object"}

                response = await self._client.chat.completions.create(**kwargs)
                return response.choices[0].message.content

            except RateLimitError as e:
                last_exc = e
                if attempt < MAX_RETRIES - 1:
                    backoff = BASE_BACKOFF_SECONDS * (2 ** attempt)
                    logger.warning(
                        f"Rate limit hit on {current_model} (attempt {attempt + 1}). "
                        f"Backing off {backoff}s."
                    )
                    await asyncio.sleep(backoff)
                    if attempt == 1 and current_model == PRIMARY_MODEL:
                        logger.warning(f"Switching to fallback model: {FALLBACK_MODEL}")
                        current_model = FALLBACK_MODEL
            except Exception as e:
                last_exc = e
                logger.error(f"Groq API error on attempt {attempt + 1}: {e}")
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(BASE_BACKOFF_SECONDS)

        raise RuntimeError(
            f"Groq API call failed after {MAX_RETRIES} attempts. "
            f"Last error: {last_exc}"
        )
