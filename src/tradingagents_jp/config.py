from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    database_path: Path
    api_token: str
    llm_provider: str
    llm_base_url: str
    llm_model: str
    llm_api_key: str
    llm_timeout: float


def load_settings() -> Settings:
    provider = os.getenv("TRADINGAGENTS_JP_LLM_PROVIDER", "rules").strip().lower()
    if provider not in {"rules", "openai-compatible", "ksbrain"}:
        raise ValueError(
            "TRADINGAGENTS_JP_LLM_PROVIDER must be rules, openai-compatible, or ksbrain"
        )
    return Settings(
        host=os.getenv("TRADINGAGENTS_JP_HOST", "127.0.0.1"),
        port=int(os.getenv("TRADINGAGENTS_JP_PORT", "18337")),
        database_path=Path(
            os.getenv(
                "TRADINGAGENTS_JP_DATABASE",
                "data/tradingagents_jp.sqlite3",
            )
        ),
        api_token=os.getenv("TRADINGAGENTS_JP_API_TOKEN", ""),
        llm_provider=provider,
        llm_base_url=os.getenv(
            "TRADINGAGENTS_JP_LLM_BASE_URL",
            "http://127.0.0.1:18338/v1",
        ).rstrip("/"),
        llm_model=os.getenv(
            "TRADINGAGENTS_JP_LLM_MODEL",
            "ksbrain-gemma4",
        ),
        llm_api_key=os.getenv("TRADINGAGENTS_JP_LLM_API_KEY", ""),
        llm_timeout=float(os.getenv("TRADINGAGENTS_JP_LLM_TIMEOUT", "600")),
    )
