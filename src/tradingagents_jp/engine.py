from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from .config import Settings
from .llm import OpenAICompatibleLLM
from .ksbrain import KsbrainClient, KsbrainJudgment
from .models import (
    AgentOpinion,
    AnalysisRequest,
    AnalysisRun,
    DebateResult,
    FinalDecision,
    MarketSnapshot,
    RiskOpinion,
    Stance,
)


def _stance(score: float) -> str:
    if score >= 0.2:
        return "強気"
    if score <= -0.2:
        return "弱気"
    return "中立"


def _clip(value: float, low: float = -1, high: float = 1) -> float:
    return max(low, min(high, value))


def _context_score(text: str) -> float:
    positive = ("増益", "上方修正", "最高益", "増配", "自社株買い", "受注増", "成長")
    negative = ("減益", "下方修正", "赤字", "減配", "不正", "訴訟", "受注減")
    pos = sum(text.count(word) for word in positive)
    neg = sum(text.count(word) for word in negative)
    if not pos and not neg:
        return 0
    return _clip((pos - neg) / max(pos + neg, 2))


def rule_analysts(
    request: AnalysisRequest,
    market: MarketSnapshot,
) -> list[AgentOpinion]:
    technical_score = 0.0
    evidence = []
    risks = []
    if market.price > market.sma_20:
        technical_score += 0.3
        evidence.append(f"株価 {market.price:,.0f}円は20日移動平均を上回る")
    else:
        technical_score -= 0.3
        risks.append(f"株価 {market.price:,.0f}円は20日移動平均を下回る")
    technical_score += _clip(market.momentum_20d_pct / 20) * 0.35
    evidence.append(f"20日モメンタム {market.momentum_20d_pct:+.2f}%")
    if market.rsi_14 >= 70:
        technical_score -= 0.2
        risks.append(f"RSI {market.rsi_14:.1f}で買われ過ぎ圏")
    elif market.rsi_14 <= 30:
        technical_score += 0.15
        evidence.append(f"RSI {market.rsi_14:.1f}で売られ過ぎ圏")
    else:
        evidence.append(f"RSI {market.rsi_14:.1f}は中立圏")
    if market.volatility_20d_pct >= 40:
        technical_score -= 0.15
        risks.append(f"年率換算ボラティリティ {market.volatility_20d_pct:.1f}%")
    technical_score = _clip(technical_score)

    analysts = [
        AgentOpinion(
            role="technical",
            label="テクニカル分析担当",
            stance=_stance(technical_score),
            score=round(technical_score, 3),
            confidence=0.78,
            thesis="価格系列からトレンド、過熱感、変動リスクを評価しました。",
            evidence=evidence,
            risks=risks,
            evidence_status="取得済み",
        )
    ]
    for role, label, context in (
        ("fundamentals", "企業価値分析担当", request.fundamentals_context),
        ("news", "ニュース・適時開示担当", request.news_context),
    ):
        if context.strip():
            score = _context_score(context)
            analysts.append(
                AgentOpinion(
                    role=role,
                    label=label,
                    stance=_stance(score),
                    score=round(score, 3),
                    confidence=0.45,
                    thesis="入力された文章に含まれる明示的な材料を評価しました。",
                    evidence=[context.strip()[:240]],
                    risks=["一次資料との照合が必要です"],
                    evidence_status="ユーザー入力",
                )
            )
        else:
            analysts.append(
                AgentOpinion(
                    role=role,
                    label=label,
                    stance="中立",
                    score=0,
                    confidence=0,
                    thesis="判断に必要な証拠が入力されていません。",
                    evidence=[],
                    risks=["証拠不足のため最終判断の確信度を下げます"],
                    evidence_status="不足",
                )
            )
    analysts.append(
        AgentOpinion(
            role="macro",
            label="日本市場環境担当",
            stance="中立",
            score=0,
            confidence=0,
            thesis="為替、金利、TOPIX、業種指数が未入力です。",
            evidence=[],
            risks=["市場環境データが不足しています"],
            evidence_status="不足",
        )
    )
    return analysts


def rule_debate(analysts: list[AgentOpinion]) -> DebateResult:
    strongest_bull = max(analysts, key=lambda item: item.score)
    strongest_bear = min(analysts, key=lambda item: item.score)
    weighted = sum(item.score * item.confidence for item in analysts)
    weights = sum(item.confidence for item in analysts)
    missing = [item.label for item in analysts if item.evidence_status == "不足"]
    return DebateResult(
        bull_case=f"{strongest_bull.label}: {strongest_bull.thesis} "
        + (" / ".join(strongest_bull.evidence[:2]) or "強い根拠なし"),
        bear_case=f"{strongest_bear.label}: "
        + (" / ".join(strongest_bear.risks[:2]) or strongest_bear.thesis),
        unresolved=[f"{label}の証拠が不足" for label in missing],
        net_score=round(_clip(weighted / weights if weights else 0), 3),
    )


def rule_risks(
    request: AnalysisRequest,
    market: MarketSnapshot,
    debate: DebateResult,
) -> list[RiskOpinion]:
    volatility_penalty = max(0, market.volatility_20d_pct - 25) / 5
    base = {"積極": 25.0, "中立": 15.0, "保守": 8.0}
    results = []
    for profile in ("積極", "中立", "保守"):
        allocation = max(0, base[profile] - volatility_penalty)
        threshold = {"積極": -0.1, "中立": 0.05, "保守": 0.2}[profile]
        approved = debate.net_score >= threshold
        conditions = ["人間が注文前に最終確認する", "1銘柄への集中を避ける"]
        if market.volatility_20d_pct >= 35:
            conditions.append("高ボラティリティのため配分を縮小する")
        if debate.unresolved:
            conditions.append("不足資料を確認するまで確信度を上げない")
        results.append(
            RiskOpinion(
                profile=profile,
                approved=approved,
                max_allocation_pct=round(allocation if approved else 0, 1),
                rationale=(
                    f"合議スコア {debate.net_score:+.2f}、"
                    f"20日ボラティリティ {market.volatility_20d_pct:.1f}%を評価。"
                ),
                conditions=conditions,
            )
        )
    return results


def rule_decision(
    request: AnalysisRequest,
    market: MarketSnapshot,
    analysts: list[AgentOpinion],
    debate: DebateResult,
    risks: list[RiskOpinion],
) -> FinalDecision:
    missing = [
        f"{item.label}の証拠"
        for item in analysts
        if item.evidence_status == "不足"
    ]
    evidence_coverage = sum(item.evidence_status != "不足" for item in analysts) / len(
        analysts
    )
    confidence = min(
        0.85,
        abs(debate.net_score) * 0.65 + evidence_coverage * 0.35,
    )
    selected = next(item for item in risks if item.profile == request.risk_profile)
    if debate.net_score >= 0.2 and selected.approved:
        action = "買い検討"
        invalidation = min(market.sma_20, market.price * 0.93)
    elif debate.net_score <= -0.2:
        action = "売り検討"
        invalidation = max(market.sma_20, market.price * 1.07)
    else:
        action = "保有"
        invalidation = None
    if missing and confidence < 0.45:
        action = "保有"
        invalidation = None
    return FinalDecision(
        action=action,
        confidence=round(confidence, 3),
        score=debate.net_score,
        max_allocation_pct=selected.max_allocation_pct if action == "買い検討" else 0,
        reference_price=market.price,
        invalidation_price=round(invalidation, 2) if invalidation else None,
        summary=(
            f"{len(analysts)}担当の評価と強弱討論を統合。"
            f"{request.risk_profile}リスク基準では「{action}」です。"
        ),
        conditions=selected.conditions,
        missing_evidence=missing,
    )


class LLMOpinionPayload(BaseModel):
    stance: Stance
    score: float = Field(ge=-1, le=1)
    confidence: float = Field(ge=0, le=1)
    thesis: str
    evidence: list[str]
    risks: list[str]


class TradingAgentsEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.llm = OpenAICompatibleLLM(settings)
        self.ksbrain = KsbrainClient(settings)

    async def analyze(
        self,
        request: AnalysisRequest,
        market: MarketSnapshot,
    ) -> AnalysisRun:
        analysts = rule_analysts(request, market)
        engine_name = "rules-v1（明示的ルール）"
        if self.settings.llm_provider == "openai-compatible":
            analysts = await self._llm_analysts(request, market, analysts)
            engine_name = f"multi-agent LLM ({self.settings.llm_model})"
        elif self.settings.llm_provider == "ksbrain":
            analysts = await self._ksbrain_analysts(request, market, analysts)
            engine_name = f"Kurage Stock Brain ({self.settings.llm_model})"
        debate = rule_debate(analysts)
        risks = rule_risks(request, market, debate)
        decision = rule_decision(request, market, analysts, debate, risks)
        return AnalysisRun(
            id=uuid.uuid4().hex[:16],
            created_at=datetime.now(timezone.utc),
            engine=engine_name,
            request=request,
            market=market,
            analysts=analysts,
            debate=debate,
            risks=risks,
            decision=decision,
        )

    async def _llm_analysts(
        self,
        request: AnalysisRequest,
        market: MarketSnapshot,
        baselines: list[AgentOpinion],
    ) -> list[AgentOpinion]:
        """担当ごとの評価は互いに独立なので並列に投げる。
        直列だと担当数×LLM往復で1分を超え、ゲートウェイのタイムアウトに当たる。"""

        async def evaluate(baseline: AgentOpinion) -> AgentOpinion:
            evidence_packet = {
                "market": market.model_dump(mode="json"),
                "fundamentals_context": request.fundamentals_context,
                "news_context": request.news_context,
                "assigned_role": baseline.label,
                "available_evidence_status": baseline.evidence_status,
            }
            payload = await self.llm.complete_json(
                system=(
                    "あなたは日本株投資委員会の独立した分析担当です。"
                    "入力にない事実を作らず、証拠不足を明言してください。"
                    "売買執行はせず、JSONだけを返してください。"
                ),
                prompt=(
                    f"次の証拠だけで{baseline.label}として評価してください。\n"
                    f"{json.dumps(evidence_packet, ensure_ascii=False)}\n"
                    '形式: {"stance":"強気|中立|弱気","score":-1から1,'
                    '"confidence":0から1,"thesis":"要約","evidence":["根拠"],'
                    '"risks":["反対材料"]}'
                ),
                response_model=LLMOpinionPayload,
            )
            return AgentOpinion(
                role=baseline.role,
                label=baseline.label,
                stance=payload.stance,
                score=payload.score,
                confidence=payload.confidence,
                thesis=payload.thesis,
                evidence=payload.evidence,
                risks=payload.risks,
                evidence_status=baseline.evidence_status,
            )

        return list(await asyncio.gather(*(evaluate(b) for b in baselines)))

    async def _ksbrain_analysts(
        self,
        request: AnalysisRequest,
        market: MarketSnapshot,
        baselines: list[AgentOpinion],
    ) -> list[AgentOpinion]:
        judgments = await self.ksbrain.analyze_roles(request, market)
        results = []
        for baseline in baselines:
            judgment, evidence = judgments[baseline.role]
            cited = [
                f"{evidence[evidence_id].title} ({evidence_id})"
                for evidence_id in judgment.evidence_ids
                if evidence_id in evidence
            ]
            results.append(
                AgentOpinion(
                    role=baseline.role,
                    label=baseline.label,
                    stance=self._ksbrain_stance(judgment),
                    score=self._ksbrain_score(judgment),
                    confidence=judgment.confidence,
                    thesis=judgment.summary,
                    evidence=cited,
                    risks=judgment.risks,
                    evidence_status=(
                        "不足"
                        if judgment.data_quality == "insufficient"
                        else baseline.evidence_status
                    ),
                )
            )
        return results

    @staticmethod
    def _ksbrain_stance(judgment: KsbrainJudgment) -> Stance:
        return {
            "bullish": "強気",
            "neutral": "中立",
            "bearish": "弱気",
        }[judgment.signal]

    @staticmethod
    def _ksbrain_score(judgment: KsbrainJudgment) -> float:
        direction = {"bullish": 1, "neutral": 0, "bearish": -1}[judgment.signal]
        return round(direction * judgment.confidence, 3)
