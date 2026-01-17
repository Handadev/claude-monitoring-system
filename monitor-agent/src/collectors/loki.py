"""Loki 로그 수집기"""

import logging
from datetime import datetime, timedelta
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class LokiCollector:
    """Loki에서 로그를 수집하는 클래스"""

    def __init__(self, base_url: str, timeout: float = 30.0):
        """
        Args:
            base_url: Loki 서버 URL (예: http://loki:3100)
            timeout: HTTP 요청 타임아웃 (초)
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        """HTTP 클라이언트 반환 (lazy initialization)"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self) -> None:
        """HTTP 클라이언트 종료"""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    @staticmethod
    def _to_nanoseconds(dt: datetime) -> int:
        """datetime을 나노초 타임스탬프로 변환"""
        return int(dt.timestamp() * 1_000_000_000)

    async def query_range(
        self,
        query: str,
        start: datetime,
        end: datetime,
        limit: int = 100,
        direction: str = "backward"
    ) -> dict[str, Any]:
        """
        LogQL range query 실행

        Args:
            query: LogQL 쿼리
            start: 시작 시간
            end: 종료 시간
            limit: 결과 제한 개수
            direction: 정렬 방향 (backward: 최신순, forward: 오래된순)

        Returns:
            Loki API 응답
        """
        client = await self._get_client()

        try:
            response = await client.get(
                f"{self.base_url}/loki/api/v1/query_range",
                params={
                    "query": query,
                    "start": self._to_nanoseconds(start),
                    "end": self._to_nanoseconds(end),
                    "limit": limit,
                    "direction": direction
                }
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Loki query_range failed: {e}")
            raise

    async def query(self, query: str, limit: int = 100) -> dict[str, Any]:
        """
        LogQL instant query 실행

        Args:
            query: LogQL 쿼리
            limit: 결과 제한 개수

        Returns:
            Loki API 응답
        """
        client = await self._get_client()

        try:
            response = await client.get(
                f"{self.base_url}/loki/api/v1/query",
                params={
                    "query": query,
                    "limit": limit
                }
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Loki query failed: {e}")
            raise

    async def get_labels(self) -> dict[str, Any]:
        """
        사용 가능한 모든 레이블 조회

        Returns:
            레이블 목록
        """
        client = await self._get_client()

        try:
            response = await client.get(f"{self.base_url}/loki/api/v1/labels")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Loki labels query failed: {e}")
            raise

    async def get_label_values(self, label: str) -> dict[str, Any]:
        """
        특정 레이블의 값 목록 조회

        Args:
            label: 레이블 이름

        Returns:
            레이블 값 목록
        """
        client = await self._get_client()

        try:
            response = await client.get(
                f"{self.base_url}/loki/api/v1/label/{label}/values"
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Loki label values query failed: {e}")
            raise

    async def get_error_logs(
        self,
        job: str = "spring-app",
        minutes: int = 5,
        limit: int = 50
    ) -> dict[str, Any]:
        """
        에러 로그 조회

        Args:
            job: 대상 job 이름
            minutes: 조회 기간 (분)
            limit: 결과 제한 개수

        Returns:
            에러 로그 목록
        """
        end = datetime.utcnow()
        start = end - timedelta(minutes=minutes)
        query = f'{{job="{job}"}} |= "ERROR"'

        return await self.query_range(query, start, end, limit)

    async def get_warn_logs(
        self,
        job: str = "spring-app",
        minutes: int = 5,
        limit: int = 50
    ) -> dict[str, Any]:
        """
        경고 로그 조회

        Args:
            job: 대상 job 이름
            minutes: 조회 기간 (분)
            limit: 결과 제한 개수

        Returns:
            경고 로그 목록
        """
        end = datetime.utcnow()
        start = end - timedelta(minutes=minutes)
        query = f'{{job="{job}"}} |= "WARN"'

        return await self.query_range(query, start, end, limit)

    async def get_exception_logs(
        self,
        job: str = "spring-app",
        minutes: int = 5,
        limit: int = 50
    ) -> dict[str, Any]:
        """
        예외(Exception) 로그 조회

        Args:
            job: 대상 job 이름
            minutes: 조회 기간 (분)
            limit: 결과 제한 개수

        Returns:
            예외 로그 목록
        """
        end = datetime.utcnow()
        start = end - timedelta(minutes=minutes)
        query = f'{{job="{job}"}} |~ "(?i)exception|stacktrace"'

        return await self.query_range(query, start, end, limit)

    async def get_recent_logs(
        self,
        job: str = "spring-app",
        minutes: int = 5,
        limit: int = 100
    ) -> dict[str, Any]:
        """
        최근 로그 조회

        Args:
            job: 대상 job 이름
            minutes: 조회 기간 (분)
            limit: 결과 제한 개수

        Returns:
            최근 로그 목록
        """
        end = datetime.utcnow()
        start = end - timedelta(minutes=minutes)
        query = f'{{job="{job}"}}'

        return await self.query_range(query, start, end, limit)

    async def search_logs(
        self,
        job: str,
        search_term: str,
        minutes: int = 5,
        limit: int = 50
    ) -> dict[str, Any]:
        """
        로그 검색

        Args:
            job: 대상 job 이름
            search_term: 검색어
            minutes: 조회 기간 (분)
            limit: 결과 제한 개수

        Returns:
            검색된 로그 목록
        """
        end = datetime.utcnow()
        start = end - timedelta(minutes=minutes)
        query = f'{{job="{job}"}} |= "{search_term}"'

        return await self.query_range(query, start, end, limit)

    async def collect_all_logs(
        self,
        job: str = "spring-app",
        minutes: int = 5
    ) -> dict[str, Any]:
        """
        모든 주요 로그 수집

        Args:
            job: 대상 job 이름
            minutes: 조회 기간 (분)

        Returns:
            수집된 로그 데이터
        """
        logs = {}

        try:
            error_logs = await self.get_error_logs(job, minutes)
            logs["error_logs"] = self._extract_logs(error_logs)
        except Exception as e:
            logger.warning(f"Failed to get error logs: {e}")
            logs["error_logs"] = []

        try:
            warn_logs = await self.get_warn_logs(job, minutes)
            logs["warn_logs"] = self._extract_logs(warn_logs)
        except Exception as e:
            logger.warning(f"Failed to get warn logs: {e}")
            logs["warn_logs"] = []

        try:
            exception_logs = await self.get_exception_logs(job, minutes)
            logs["exception_logs"] = self._extract_logs(exception_logs)
        except Exception as e:
            logger.warning(f"Failed to get exception logs: {e}")
            logs["exception_logs"] = []

        logs["error_count"] = len(logs["error_logs"])
        logs["warn_count"] = len(logs["warn_logs"])
        logs["exception_count"] = len(logs["exception_logs"])
        logs["collected_at"] = datetime.utcnow().isoformat()
        logs["period_minutes"] = minutes

        return logs

    @staticmethod
    def _extract_logs(response: dict[str, Any]) -> list[dict[str, Any]]:
        """응답에서 로그 목록 추출"""
        if response.get("status") != "success":
            return []

        result = response.get("data", {}).get("result", [])
        extracted = []

        for stream in result:
            labels = stream.get("stream", {})
            values = stream.get("values", [])

            for value in values:
                if len(value) >= 2:
                    try:
                        timestamp_ns = int(value[0])
                        timestamp = datetime.fromtimestamp(
                            timestamp_ns / 1_000_000_000
                        )
                        extracted.append({
                            "timestamp": timestamp.isoformat(),
                            "labels": labels,
                            "message": value[1]
                        })
                    except (ValueError, TypeError, OSError):
                        continue

        return extracted
