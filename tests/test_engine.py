import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from tradingagents_jp.config import Settings
from tradingagents_jp.engine import TradingAgentsEngine
from tradingagents_jp.ksbrain import KsbrainEvidence, KsbrainJudgment
from tradingagents_jp.models import AnalysisRequest, MarketSnapshot


def settings() -> Settings:
    return Settings(
        host="127.0.0.1",
        port=18337,
        database_path=Path(":memory:"),
        api_token="",
        llm_provider="rules",
        llm_base_url="http://127.0.0.1:18328/v1",
        llm_model="kcbrain-gemma4",
        llm_api_key="",
        llm_timeout=10,
    )


def market() -> MarketSnapshot:
    return MarketSnapshot(
        symbol="7203",
        name="トヨタ自動車",
        as_of=datetime.now(timezone.utc),
        source="test fixture",
        price=3000,
        previous_close=2970,
        change_1d_pct=1.01,
        momentum_20d_pct=12,
        volatility_20d_pct=24,
        sma_5=2950,
        sma_20=2800,
        rsi_14=61,
        volume_ratio_20d=1.3,
        observations=60,
    )


def test_rule_engine_exposes_missing_evidence() -> None:
    request = AnalysisRequest(symbol="7203")
    result = asyncio.run(TradingAgentsEngine(settings()).analyze(request, market()))

    assert result.engine.startswith("rules-v1")
    assert len(result.analysts) == 4
    assert result.decision.human_approval_required is True
    assert "企業価値分析担当の証拠" in result.decision.missing_evidence
    assert result.decision.action in {"買い検討", "保有", "売り検討"}
    if result.decision.action == "保有":
        assert result.decision.invalidation_price is None


def test_context_is_marked_as_user_input() -> None:
    request = AnalysisRequest(
        symbol="7203",
        fundamentals_context="会社発表では増益と増配。",
        news_context="適時開示で自社株買いを発表。",
    )
    result = asyncio.run(TradingAgentsEngine(settings()).analyze(request, market()))

    fundamentals = next(item for item in result.analysts if item.role == "fundamentals")
    news = next(item for item in result.analysts if item.role == "news")
    assert fundamentals.evidence_status == "ユーザー入力"
    assert news.evidence_status == "ユーザー入力"
    assert fundamentals.score > 0


def test_ksbrain_judgments_are_mapped_with_evidence_ids() -> None:
    engine = TradingAgentsEngine(
        replace(
            settings(),
            llm_provider="ksbrain",
            llm_base_url="http://127.0.0.1:18338/v1",
            llm_model="ksbrain-gemma4",
        )
    )
    evidence = {
        "ev_test": KsbrainEvidence(
            id="ev_test", title="7203 市場スナップショット"
        )
    }

    class FakeKsbrain:
        async def analyze_roles(self, request, snapshot):
            return {
                role: (
                    KsbrainJudgment(
                        signal="bullish" if role == "technical" else "neutral",
                        confidence=0.8 if role == "technical" else 0,
                        summary=(
                            "証拠に基づく上昇評価"
                            if role == "technical"
                            else "この分析に必要な根拠データがありません。"
                        ),
                        evidence_ids=["ev_test"] if role == "technical" else [],
                        risks=["価格反転"],
                        missing_data=[] if role == "technical" else ["evidence"],
                        data_quality=(
                            "medium" if role == "technical" else "insufficient"
                        ),
                        model=(
                            "gemma4:12b-it-qat"
                            if role == "technical"
                            else "none"
                        ),
                    ),
                    evidence,
                )
                for role in ("technical", "fundamentals", "news", "macro")
            }

    engine.ksbrain = FakeKsbrain()
    result = asyncio.run(engine.analyze(AnalysisRequest(symbol="7203"), market()))

    assert result.engine == "Kurage Stock Brain (ksbrain-gemma4)"
    technical = next(item for item in result.analysts if item.role == "technical")
    fundamentals = next(
        item for item in result.analysts if item.role == "fundamentals"
    )
    assert technical.stance == "強気"
    assert technical.evidence == [
        "7203 市場スナップショット (ev_test)"
    ]
    assert fundamentals.evidence_status == "不足"
