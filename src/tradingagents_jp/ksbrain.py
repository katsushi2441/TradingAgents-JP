from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from .config import Settings
from .llm import LLMError
from .models import AnalysisRequest, MarketSnapshot


class KsbrainEvidence(BaseModel):
    id: str
    title: str


class KsbrainJudgment(BaseModel):
    signal: Literal["bullish", "neutral", "bearish"]
    confidence: float = Field(ge=0, le=1)
    summary: str
    evidence_ids: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    data_quality: Literal["high", "medium", "low", "insufficient"]
    model: str


class KsbrainClient:
    """Thin adapter for Kurage Stock Brain's evidence-first API."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.llm_base_url.rstrip("/")
        self.api_key = settings.llm_api_key
        self.timeout = settings.llm_timeout

    @property
    def headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def analyze_roles(
        self,
        request: AnalysisRequest,
        market: MarketSnapshot,
    ) -> dict[str, tuple[KsbrainJudgment, dict[str, KsbrainEvidence]]]:
        evidence = await self._ingest_evidence(request, market)
        evidence_ids = list(evidence)
        routes = {
            "technical": "technical",
            "fundamentals": "fundamentals",
            "news": "news",
            "macro": "market-context",
        }
        results: dict[str, tuple[KsbrainJudgment, dict[str, KsbrainEvidence]]] = {}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for role, endpoint in routes.items():
                try:
                    response = await client.post(
                        f"{self.base_url}/analyze/{endpoint}",
                        headers=self.headers,
                        json={
                            "symbol": request.symbol,
                            "evidence_ids": evidence_ids,
                            "as_of": market.as_of.isoformat(),
                        },
                    )
                    response.raise_for_status()
                    judgment = KsbrainJudgment.model_validate(response.json())
                except (httpx.HTTPError, ValueError) as exc:
                    raise LLMError(
                        f"Kurage Stock Brainの{endpoint}分析に失敗しました: {exc}"
                    ) from exc
                results[role] = (judgment, evidence)
        return results

    async def _ingest_evidence(
        self,
        request: AnalysisRequest,
        market: MarketSnapshot,
    ) -> dict[str, KsbrainEvidence]:
        packets: list[dict[str, Any]] = [
            {
                "symbol": request.symbol,
                "kind": "technical",
                "title": f"{request.symbol} 市場スナップショット",
                "facts": market.model_dump(mode="json"),
                "source_name": market.source,
                "observed_at": market.as_of.isoformat(),
                "license_note": (
                    "TradingAgents-JPが取得した分析用スナップショット。"
                    "公開再配布権を付与するものではありません。"
                ),
            }
        ]
        if request.fundamentals_context.strip():
            packets.append(
                self._user_packet(
                    request.symbol,
                    "financial",
                    "ユーザー入力の決算・企業価値資料",
                    request.fundamentals_context,
                    market.as_of,
                )
            )
        if request.news_context.strip():
            packets.append(
                self._user_packet(
                    request.symbol,
                    "news",
                    "ユーザー入力のニュース・適時開示資料",
                    request.news_context,
                    market.as_of,
                )
            )

        created: dict[str, KsbrainEvidence] = {}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for packet in packets:
                try:
                    response = await client.post(
                        f"{self.base_url}/evidence",
                        headers=self.headers,
                        json=packet,
                    )
                    response.raise_for_status()
                    item = KsbrainEvidence.model_validate(response.json())
                except (httpx.HTTPError, ValueError) as exc:
                    raise LLMError(
                        f"Kurage Stock Brainへの証拠登録に失敗しました: {exc}"
                    ) from exc
                created[item.id] = item
        return created

    @staticmethod
    def _user_packet(
        symbol: str,
        kind: str,
        title: str,
        text: str,
        observed_at: datetime,
    ) -> dict[str, Any]:
        return {
            "symbol": symbol,
            "kind": kind,
            "title": title,
            "facts": {"user_supplied_text": text.strip()},
            "source_name": "TradingAgents-JP user input",
            "observed_at": observed_at.isoformat(),
            "license_note": "利用者が入力した資料。一次資料との照合が必要です。",
        }
