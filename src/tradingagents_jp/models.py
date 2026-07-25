from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


Stance = Literal["強気", "中立", "弱気"]
Action = Literal["買い検討", "保有", "売り検討"]


class MarketSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(pattern=r"^\d{4}(?:\.T)?$")
    name: str = ""
    currency: str = "JPY"
    as_of: datetime
    source: str
    price: float = Field(gt=0)
    previous_close: float = Field(gt=0)
    change_1d_pct: float
    momentum_20d_pct: float
    volatility_20d_pct: float = Field(ge=0)
    sma_5: float = Field(gt=0)
    sma_20: float = Field(gt=0)
    rsi_14: float = Field(ge=0, le=100)
    volume_ratio_20d: float = Field(ge=0)
    observations: int = Field(ge=20)


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(pattern=r"^\d{4}(?:\.T)?$")
    risk_profile: Literal["保守", "中立", "積極"] = "中立"
    investment_horizon: Literal["短期", "中期", "長期"] = "中期"
    fundamentals_context: str = Field(default="", max_length=4000)
    news_context: str = Field(default="", max_length=4000)
    snapshot: MarketSnapshot | None = None

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.removesuffix(".T")


class AgentOpinion(BaseModel):
    role: str
    label: str
    stance: Stance
    score: float = Field(ge=-1, le=1)
    confidence: float = Field(ge=0, le=1)
    thesis: str
    evidence: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    evidence_status: Literal["取得済み", "ユーザー入力", "不足"]


class DebateResult(BaseModel):
    bull_case: str
    bear_case: str
    unresolved: list[str]
    net_score: float = Field(ge=-1, le=1)


class RiskOpinion(BaseModel):
    profile: Literal["積極", "中立", "保守"]
    approved: bool
    max_allocation_pct: float = Field(ge=0, le=100)
    rationale: str
    conditions: list[str]


class FinalDecision(BaseModel):
    action: Action
    confidence: float = Field(ge=0, le=1)
    score: float = Field(ge=-1, le=1)
    max_allocation_pct: float = Field(ge=0, le=100)
    reference_price: float = Field(gt=0)
    invalidation_price: float | None = Field(default=None, gt=0)
    summary: str
    conditions: list[str]
    missing_evidence: list[str]
    human_approval_required: bool = True


class AnalysisRun(BaseModel):
    id: str
    created_at: datetime
    engine: str
    request: AnalysisRequest
    market: MarketSnapshot
    analysts: list[AgentOpinion]
    debate: DebateResult
    risks: list[RiskOpinion]
    decision: FinalDecision


class AnalysisListItem(BaseModel):
    id: str
    created_at: datetime
    symbol: str
    name: str
    action: Action
    confidence: float
    reference_price: float
    engine: str

