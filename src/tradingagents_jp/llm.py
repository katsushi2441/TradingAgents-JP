from __future__ import annotations

import json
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
            "max_tokens": 1800,
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(timeout=self.settings.llm_timeout) as client:
                response = await client.post(
                    f"{self.settings.llm_base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
                content = body["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"LLM API呼び出しに失敗しました: {exc}") from exc
        try:
            return response_model.model_validate(extract_json_object(content))
        except ValidationError as exc:
            raise LLMError(f"LLM応答が出力契約に違反しています: {exc}") from exc

