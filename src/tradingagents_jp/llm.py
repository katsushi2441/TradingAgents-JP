from __future__ import annotations

import json
import os
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import Settings


T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


def extract_json_object(content: str) -> dict:
    start = content.find("{")
    end = content.rfind("}")
    if start < 0 or end <= start:
        raise LLMError("LLM応答にJSONオブジェクトがありません")
    try:
        value = json.loads(content[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError(f"LLM応答のJSONを解析できません: {exc}") from exc
    if not isinstance(value, dict):
        raise LLMError("LLM応答はJSONオブジェクトである必要があります")
    return value


class OpenAICompatibleLLM:
    MAX_ATTEMPTS = 3

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def complete_json(
        self,
        *,
        system: str,
        prompt: str,
        response_model: type[T],
    ) -> T:
        headers = {"Content-Type": "application/json"}
        if self.settings.llm_api_key:
            headers["Authorization"] = f"Bearer {self.settings.llm_api_key}"
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            # 推論型モデル(deepseek-v4-flash等)は推論トークンもこの枠を消費するため、
            # 1800では推論だけで枠を使い切りcontentが空になる(=JSONなしエラー)。
            "max_tokens": int(os.environ.get("TRADINGAGENTS_JP_LLM_MAX_TOKENS", "8192")),
            "stream": False,
        }
        # 推論型モデル(deepseek-v4-flash等)は間欠的に content が空で
        # reasoning_content だけ返す。空やJSON無しは即失敗にせず数回やり直す。
        last_error: Exception | None = None
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            try:
                async with httpx.AsyncClient(timeout=self.settings.llm_timeout) as client:
                    response = await client.post(
                        f"{self.settings.llm_base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    response.raise_for_status()
                    body = response.json()
                    content = body["choices"][0]["message"].get("content") or ""
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
                last_error = LLMError(f"LLM API呼び出しに失敗しました: {exc}")
                if attempt < self.MAX_ATTEMPTS:
                    continue
                raise last_error from exc
            try:
                return response_model.model_validate(extract_json_object(content))
            except (LLMError, ValidationError, ValueError) as exc:
                last_error = LLMError(f"LLM応答が出力契約に違反しています: {exc}")
                if attempt < self.MAX_ATTEMPTS:
                    continue
                raise last_error from exc
        raise last_error if last_error else LLMError("LLM応答を取得できませんでした")

