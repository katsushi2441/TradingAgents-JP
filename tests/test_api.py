from datetime import datetime, timezone
from dataclasses import replace

from fastapi.testclient import TestClient

from tradingagents_jp import api
from tradingagents_jp.models import MarketSnapshot
from tradingagents_jp.storage import AnalysisRepository


def fixture_market() -> MarketSnapshot:
    return MarketSnapshot(
        symbol="7203",
        name="トヨタ自動車",
        as_of=datetime.now(timezone.utc),
        source="test fixture",
        price=3000,
        previous_close=2970,
        change_1d_pct=1.01,
        momentum_20d_pct=8,
        volatility_20d_pct=22,
        sma_5=2950,
        sma_20=2850,
        rsi_14=58,
        volume_ratio_20d=1.2,
        observations=60,
    )


def test_health() -> None:
    with TestClient(api.app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["execution"] == "disabled"


def test_analysis_is_persisted(monkeypatch, tmp_path) -> None:
    repository = AnalysisRepository(tmp_path / "test.sqlite3")
    repository.initialize()
    monkeypatch.setattr(api, "repository", repository)

    async def fake_fetch(_: str) -> MarketSnapshot:
        return fixture_market()

    monkeypatch.setattr(api.market_data, "fetch", fake_fetch)
    with TestClient(api.app) as client:
        created = client.post("/api/analyses", json={"symbol": "7203"})
        listed = client.get("/api/analyses")

    assert created.status_code == 201
    assert created.json()["market"]["source"] == "test fixture"
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == created.json()["id"]


def test_snapshot_symbol_must_match() -> None:
    snapshot = fixture_market().model_copy(update={"symbol": "6758"})
    with TestClient(api.app) as client:
        response = client.post(
            "/api/analyses",
            json={"symbol": "7203", "snapshot": snapshot.model_dump(mode="json")},
        )
    assert response.status_code == 422


def test_analysis_requires_token_when_configured(monkeypatch) -> None:
    monkeypatch.setattr(api, "settings", replace(api.settings, api_token="secret"))
    with TestClient(api.app) as client:
        response = client.post("/api/analyses", json={"symbol": "7203"})
    assert response.status_code == 401


def test_health_stays_public_when_token_is_configured(monkeypatch) -> None:
    monkeypatch.setattr(api, "settings", replace(api.settings, api_token="secret"))
    with TestClient(api.app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
