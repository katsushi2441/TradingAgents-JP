from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone

import httpx

from .models import MarketSnapshot


class MarketDataError(RuntimeError):
    pass


COMPANY_NAMES = {
    "6758": "ソニーグループ",
    "6861": "キーエンス",
    "7203": "トヨタ自動車",
    "7974": "任天堂",
    "8306": "三菱UFJフィナンシャル・グループ",
    "9983": "ファーストリテイリング",
    "9984": "ソフトバンクグループ",
}


def _rsi(values: list[float], periods: int = 14) -> float:
    changes = [b - a for a, b in zip(values[-periods - 1 : -1], values[-periods:])]
    gains = [max(change, 0) for change in changes]
    losses = [max(-change, 0) for change in changes]
    avg_gain = sum(gains) / periods
    avg_loss = sum(losses) / periods
    if avg_loss == 0:
        return 100.0 if avg_gain else 50.0
    return 100 - (100 / (1 + avg_gain / avg_loss))


def snapshot_from_series(
    symbol: str,
    closes: list[float],
    volumes: list[float],
    timestamps: list[int],
    *,
    source: str,
    name: str = "",
) -> MarketSnapshot:
    usable = [
        (close, volume, timestamp)
        for close, volume, timestamp in zip(closes, volumes, timestamps)
        if close is not None and close > 0 and volume is not None
    ]
    if len(usable) < 21:
        raise MarketDataError("20営業日分を超える有効な価格データが必要です")

    clean_closes = [float(row[0]) for row in usable]
    clean_volumes = [float(row[1]) for row in usable]
    clean_timestamps = [int(row[2]) for row in usable]
    price = clean_closes[-1]
    previous_close = clean_closes[-2]
    returns = [
        math.log(b / a)
        for a, b in zip(clean_closes[-21:-1], clean_closes[-20:])
        if a > 0 and b > 0
    ]
    volatility = statistics.pstdev(returns) * math.sqrt(252) * 100
    avg_volume = sum(clean_volumes[-20:]) / 20

    normalized = symbol.removesuffix(".T")
    return MarketSnapshot(
        symbol=normalized,
        name=name or COMPANY_NAMES.get(normalized, normalized),
        as_of=datetime.fromtimestamp(clean_timestamps[-1], tz=timezone.utc),
        source=source,
        price=round(price, 2),
        previous_close=round(previous_close, 2),
        change_1d_pct=round((price / previous_close - 1) * 100, 2),
        momentum_20d_pct=round((price / clean_closes[-21] - 1) * 100, 2),
        volatility_20d_pct=round(volatility, 2),
        sma_5=round(sum(clean_closes[-5:]) / 5, 2),
        sma_20=round(sum(clean_closes[-20:]) / 20, 2),
        rsi_14=round(_rsi(clean_closes), 2),
        volume_ratio_20d=round(
            clean_volumes[-1] / avg_volume if avg_volume else 0,
            2,
        ),
        observations=len(clean_closes),
    )


class YahooJapanMarketData:
    def __init__(self, timeout: float = 12) -> None:
        self.timeout = timeout

    async def fetch(self, symbol: str) -> MarketSnapshot:
        normalized = symbol.removesuffix(".T")
        ticker = f"{normalized}.T"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
        params = {"range": "3mo", "interval": "1d", "events": "div,splits"}
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                headers={"User-Agent": "TradingAgents-JP/0.1"},
            ) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise MarketDataError(f"市場データ取得に失敗しました: {exc}") from exc

        chart = payload.get("chart", {})
        if chart.get("error"):
            raise MarketDataError(f"市場データ提供元エラー: {chart['error']}")
        results = chart.get("result") or []
        if not results:
            raise MarketDataError(f"{ticker}の市場データがありません")
        result = results[0]
        quote = (result.get("indicators", {}).get("quote") or [{}])[0]
        meta = result.get("meta", {})
        return snapshot_from_series(
            normalized,
            quote.get("close") or [],
            quote.get("volume") or [],
            result.get("timestamp") or [],
            source="Yahoo Finance chart API",
            name=meta.get("longName") or meta.get("shortName") or "",
        )
