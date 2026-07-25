from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import load_settings
from .engine import TradingAgentsEngine
from .llm import LLMError
from .market import MarketDataError, YahooJapanMarketData
from .models import AnalysisListItem, AnalysisRequest, AnalysisRun, MarketSnapshot
from .storage import AnalysisRepository


settings = load_settings()
repository = AnalysisRepository(settings.database_path)
market_data = YahooJapanMarketData()
engine = TradingAgentsEngine(settings)
static_dir = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    repository.initialize()
    yield


app = FastAPI(
    title="TradingAgents-JP",
    version=__version__,
    description="日本株の監査可能なマルチエージェント分析MVP",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=static_dir), name="static")
app.mount("/assets", StaticFiles(directory=static_dir), name="assets")


def require_api_token(
    request: Request,
    x_tajp_token: str | None = Header(default=None),
) -> None:
    if request.client and request.client.host in {"127.0.0.1", "::1"}:
        return
    if settings.api_token and (
        x_tajp_token is None
        or not secrets.compare_digest(x_tajp_token, settings.api_token)
    ):
        raise HTTPException(401, "APIトークンが必要です")


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/api/health")
async def health() -> dict:
    return {
        "ok": True,
        "service": "TradingAgents-JP",
        "version": __version__,
        "analysis_engine": settings.llm_provider,
        "analysis_model": settings.llm_model,
        "execution": "disabled",
        "human_approval_required": True,
    }


@app.get(
    "/api/market/{symbol}",
    response_model=MarketSnapshot,
    dependencies=[Depends(require_api_token)],
)
async def get_market(symbol: str) -> MarketSnapshot:
    if not (len(symbol.removesuffix(".T")) == 4 and symbol.removesuffix(".T").isdigit()):
        raise HTTPException(422, "東証の4桁証券コードを入力してください")
    try:
        return await market_data.fetch(symbol)
    except MarketDataError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post(
    "/api/analyses",
    response_model=AnalysisRun,
    status_code=201,
    dependencies=[Depends(require_api_token)],
)
async def create_analysis(payload: AnalysisRequest) -> AnalysisRun:
    try:
        market = payload.snapshot or await market_data.fetch(payload.symbol)
        if market.symbol.removesuffix(".T") != payload.symbol:
            raise HTTPException(422, "分析銘柄と市場スナップショットの銘柄が一致しません")
        run = await engine.analyze(payload, market)
    except MarketDataError as exc:
        raise HTTPException(502, str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(502, str(exc)) from exc
    repository.save(run)
    return run


@app.get(
    "/api/analyses",
    response_model=list[AnalysisListItem],
    dependencies=[Depends(require_api_token)],
)
async def list_analyses(limit: int = Query(30, ge=1, le=100)) -> list[AnalysisListItem]:
    return repository.list(limit)


@app.get(
    "/api/analyses/{run_id}",
    response_model=AnalysisRun,
    dependencies=[Depends(require_api_token)],
)
async def get_analysis(run_id: str) -> AnalysisRun:
    run = repository.get(run_id)
    if run is None:
        raise HTTPException(404, "分析結果が見つかりません")
    return run
