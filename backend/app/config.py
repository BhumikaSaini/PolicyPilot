from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Groq
    groq_api_key: str
    groq_primary_model: str = "llama-3.3-70b-versatile"
    groq_fallback_model: str = "llama-3.1-8b-instant"

    # Retrieval
    comparison_concurrency_limit: int = 5
    retrieval_top_k: int = 8
    rerank_top_n: int = 4
    context_max_tokens: int = 2000

    # Evaluation (optional — only needed when running evals)
    wandb_api_key: str = ""
    wandb_project: str = "policypilot-evals"

    # Logging
    log_level: str = "INFO"


settings = Settings()
