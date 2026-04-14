"""
File-based prompt management. All prompts live as .txt files in backend/prompts/,
loaded on first access and cached in memory. Variables are injected via {placeholder}
slots; dict values are auto-serialized to formatted JSON so Pydantic schemas
injected via {output_schema} never drift from their models.
"""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"


class PromptRegistry:
    _cache: dict[str, str] = {}

    @classmethod
    def get(cls, name: str, **kwargs) -> str:
        """
        Load a prompt template by name and inject variables.

        Args:
            name: Relative path under prompts/ without .txt extension.
            **kwargs: Variables for {placeholder} slots. Dict values are
                      serialized to formatted JSON automatically.

        Raises:
            FileNotFoundError: If the prompt file does not exist.
        """
        if name not in cls._cache:
            path = PROMPTS_DIR / f"{name}.txt"
            if not path.exists():
                raise FileNotFoundError(
                    f"Prompt template not found: {path}. "
                    f"Available prompts: {cls.list_prompts()}"
                )
            cls._cache[name] = path.read_text(encoding="utf-8")
            logger.debug(f"Loaded prompt template: {name}")

        template = cls._cache[name]

        fmt_kw = {
            k: json.dumps(v, indent=2) if isinstance(v, dict) else v
            for k, v in kwargs.items()
        }

        return template.format(**fmt_kw) if fmt_kw else template

    @classmethod
    def clear_cache(cls) -> None:
        """Clear the in-memory prompt cache (useful during development)."""
        cls._cache.clear()
        logger.info("Prompt cache cleared")

    @classmethod
    def list_prompts(cls) -> list[str]:
        """Return all available prompt names (relative paths without .txt)."""
        return [
            str(p.relative_to(PROMPTS_DIR)).replace(".txt", "")
            for p in PROMPTS_DIR.rglob("*.txt")
        ]
