from datetime import datetime, timezone

import pytest

from tradingagents_jp.market import MarketDataError, snapshot_from_series


def test_snapshot_computes_indicators() -> None:
    closes = [1000 + index * 5 for index in range(30)]
    volumes = [100_000] * 29 + [200_000]
    timestamps = [
        int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()) + index * 86400
        for index in range(30)
    ]

    snapshot = snapshot_from_series(
        "7203",
        closes,
        volumes,
        timestamps,
        source="test",
    )

    assert snapshot.symbol == "7203"
    assert snapshot.name == "トヨタ自動車"
    assert snapshot.price == 1145
    assert snapshot.sma_5 == 1135
    assert snapshot.momentum_20d_pct > 0
    assert snapshot.volume_ratio_20d > 1
    assert snapshot.rsi_14 == 100


def test_snapshot_rejects_short_series() -> None:
    with pytest.raises(MarketDataError, match="20営業日"):
        snapshot_from_series(
            "7203",
            [1000] * 20,
            [100] * 20,
            list(range(20)),
            source="test",
        )

