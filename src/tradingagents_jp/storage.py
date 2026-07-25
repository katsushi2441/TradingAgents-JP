from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import AnalysisListItem, AnalysisRun


class AnalysisRepository:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS analysis_runs (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    action TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )

    def save(self, run: AnalysisRun) -> None:
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                INSERT INTO analysis_runs
                    (id, created_at, symbol, action, confidence, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    run.id,
                    run.created_at.isoformat(),
                    run.request.symbol,
                    run.decision.action,
                    run.decision.confidence,
                    run.model_dump_json(),
                ),
            )

    def get(self, run_id: str) -> AnalysisRun | None:
        with sqlite3.connect(self.database_path) as connection:
            row = connection.execute(
                "SELECT payload FROM analysis_runs WHERE id = ?",
                (run_id,),
            ).fetchone()
        return AnalysisRun.model_validate_json(row[0]) if row else None

    def list(self, limit: int = 30) -> list[AnalysisListItem]:
        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                """
                SELECT payload FROM analysis_runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        items = []
        for (payload,) in rows:
            run = AnalysisRun.model_validate(json.loads(payload))
            items.append(
                AnalysisListItem(
                    id=run.id,
                    created_at=run.created_at,
                    symbol=run.request.symbol,
                    name=run.market.name,
                    action=run.decision.action,
                    confidence=run.decision.confidence,
                    reference_price=run.decision.reference_price,
                    engine=run.engine,
                )
            )
        return items

