"""분석 이력 저장 및 조회 모듈"""

import json
import aiosqlite
from datetime import datetime
from pathlib import Path
from typing import Optional


class HistoryStorage:
    """분석 이력을 SQLite에 저장하고 조회하는 클래스"""

    def __init__(self, db_path: str = "/app/data/history.db"):
        """
        Args:
            db_path: SQLite 데이터베이스 파일 경로
        """
        self.db_path = db_path
        self._ensure_data_directory()

    def _ensure_data_directory(self) -> None:
        """데이터 디렉토리가 없으면 생성"""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    async def initialize(self) -> None:
        """데이터베이스 및 테이블 초기화"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS analysis_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    root_cause TEXT,
                    evidence TEXT,
                    recommendations TEXT,
                    alert_message TEXT,
                    metrics_snapshot TEXT,
                    logs_snapshot TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_timestamp
                ON analysis_history(timestamp DESC)
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_severity
                ON analysis_history(severity)
            """)

            await db.commit()

    async def save_analysis(
        self,
        severity: str,
        summary: str,
        root_cause: Optional[str] = None,
        evidence: Optional[list] = None,
        recommendations: Optional[list] = None,
        alert_message: Optional[str] = None,
        metrics_snapshot: Optional[dict] = None,
        logs_snapshot: Optional[list] = None,
    ) -> int:
        """
        분석 결과를 저장

        Args:
            severity: 심각도 (low/medium/high/critical)
            summary: 상황 요약
            root_cause: 추정 원인
            evidence: 근거 목록
            recommendations: 권장 조치 목록
            alert_message: 알림 메시지
            metrics_snapshot: 메트릭 스냅샷
            logs_snapshot: 로그 스냅샷

        Returns:
            저장된 레코드의 ID
        """
        timestamp = datetime.utcnow().isoformat()

        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO analysis_history (
                    timestamp, severity, summary, root_cause,
                    evidence, recommendations, alert_message,
                    metrics_snapshot, logs_snapshot
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    timestamp,
                    severity,
                    summary,
                    root_cause,
                    json.dumps(evidence) if evidence else None,
                    json.dumps(recommendations) if recommendations else None,
                    alert_message,
                    json.dumps(metrics_snapshot) if metrics_snapshot else None,
                    json.dumps(logs_snapshot) if logs_snapshot else None,
                ),
            )
            await db.commit()
            return cursor.lastrowid

    async def get_recent_history(self, limit: int = 10) -> list[dict]:
        """
        최근 분석 이력 조회

        Args:
            limit: 조회할 최대 건수 (기본값: 10)

        Returns:
            분석 이력 목록 (최신순)
        """
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT id, timestamp, severity, summary, root_cause,
                       evidence, recommendations, alert_message,
                       metrics_snapshot, logs_snapshot, created_at
                FROM analysis_history
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,),
            ) as cursor:
                rows = await cursor.fetchall()
                return [self._row_to_dict(row) for row in rows]

    async def get_history_by_severity(
        self, severity: str, limit: int = 10
    ) -> list[dict]:
        """
        특정 심각도의 분석 이력 조회

        Args:
            severity: 심각도 (low/medium/high/critical)
            limit: 조회할 최대 건수

        Returns:
            분석 이력 목록
        """
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT id, timestamp, severity, summary, root_cause,
                       evidence, recommendations, alert_message,
                       metrics_snapshot, logs_snapshot, created_at
                FROM analysis_history
                WHERE severity = ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (severity, limit),
            ) as cursor:
                rows = await cursor.fetchall()
                return [self._row_to_dict(row) for row in rows]

    async def get_history_by_id(self, history_id: int) -> Optional[dict]:
        """
        ID로 분석 이력 조회

        Args:
            history_id: 분석 이력 ID

        Returns:
            분석 이력 또는 None
        """
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT id, timestamp, severity, summary, root_cause,
                       evidence, recommendations, alert_message,
                       metrics_snapshot, logs_snapshot, created_at
                FROM analysis_history
                WHERE id = ?
                """,
                (history_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return self._row_to_dict(row) if row else None

    async def get_history_count(self) -> int:
        """
        전체 분석 이력 건수 조회

        Returns:
            전체 건수
        """
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM analysis_history"
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else 0

    async def cleanup_old_history(self, keep_days: int = 30) -> int:
        """
        오래된 이력 삭제

        Args:
            keep_days: 유지할 일수 (기본값: 30일)

        Returns:
            삭제된 건수
        """
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                DELETE FROM analysis_history
                WHERE datetime(timestamp) < datetime('now', ?)
                """,
                (f"-{keep_days} days",),
            )
            await db.commit()
            return db.total_changes

    def _row_to_dict(self, row: aiosqlite.Row) -> dict:
        """
        Row 객체를 딕셔너리로 변환

        Args:
            row: aiosqlite.Row 객체

        Returns:
            딕셔너리
        """
        result = dict(row)

        if result.get("evidence"):
            result["evidence"] = json.loads(result["evidence"])
        if result.get("recommendations"):
            result["recommendations"] = json.loads(result["recommendations"])
        if result.get("metrics_snapshot"):
            result["metrics_snapshot"] = json.loads(result["metrics_snapshot"])
        if result.get("logs_snapshot"):
            result["logs_snapshot"] = json.loads(result["logs_snapshot"])

        return result
