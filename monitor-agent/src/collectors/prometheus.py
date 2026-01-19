"""Prometheus 메트릭 수집기"""

import logging
from datetime import datetime, timedelta
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class PrometheusCollector:
    """Prometheus에서 메트릭을 수집하는 클래스"""

    def __init__(self, base_url: str, timeout: float = 30.0):
        """
        Args:
            base_url: Prometheus 서버 URL (예: http://prometheus:9090)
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

    async def query(self, query: str, time: datetime | None = None) -> dict[str, Any]:
        """
        Instant query 실행

        Args:
            query: PromQL 쿼리
            time: 조회 시점 (None이면 현재 시점)

        Returns:
            Prometheus API 응답
        """
        client = await self._get_client()
        params = {"query": query}
        if time is not None:
            params["time"] = time.isoformat() + "Z"

        try:
            response = await client.get(
                f"{self.base_url}/api/v1/query",
                params=params
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Prometheus query failed: {e}")
            raise

    async def query_range(
        self,
        query: str,
        start: datetime,
        end: datetime,
        step: str = "15s"
    ) -> dict[str, Any]:
        """
        Range query 실행

        Args:
            query: PromQL 쿼리
            start: 시작 시간
            end: 종료 시간
            step: 데이터 포인트 간격

        Returns:
            Prometheus API 응답
        """
        client = await self._get_client()

        try:
            response = await client.get(
                f"{self.base_url}/api/v1/query_range",
                params={
                    "query": query,
                    "start": start.isoformat() + "Z",
                    "end": end.isoformat() + "Z",
                    "step": step
                }
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Prometheus range query failed: {e}")
            raise

    async def get_cpu_usage(self, job: str = "spring-app") -> dict[str, Any]:
        """
        CPU 사용률 조회

        Args:
            job: 대상 job 이름

        Returns:
            CPU 사용률 데이터
        """
        query = f'rate(process_cpu_seconds_total{{job="{job}"}}[1m]) * 100'
        return await self.query(query)

    async def get_memory_usage(self, job: str = "spring-app") -> dict[str, Any]:
        """
        메모리 사용량 조회

        Args:
            job: 대상 job 이름

        Returns:
            메모리 사용량 데이터 (bytes)
        """
        query = f'process_resident_memory_bytes{{job="{job}"}}'
        return await self.query(query)

    async def get_http_request_rate(
        self,
        job: str = "spring-app",
        duration: str = "5m"
    ) -> dict[str, Any]:
        """
        HTTP 요청 비율 조회

        Args:
            job: 대상 job 이름
            duration: 집계 기간

        Returns:
            초당 요청 수
        """
        query = f'sum(rate(http_server_requests_seconds_count{{job="{job}"}}[{duration}]))'
        return await self.query(query)

    async def get_http_error_rate(
        self,
        job: str = "spring-app",
        duration: str = "5m"
    ) -> dict[str, Any]:
        """
        HTTP 에러율 조회 (5xx 응답 비율)

        Args:
            job: 대상 job 이름
            duration: 집계 기간

        Returns:
            에러율 (0-1)
        """
        query = (
            f'sum(rate(http_server_requests_seconds_count{{job="{job}",status=~"5.."}}[{duration}])) / '
            f'sum(rate(http_server_requests_seconds_count{{job="{job}"}}[{duration}]))'
        )
        return await self.query(query)

    async def get_jvm_heap_usage(self, job: str = "spring-app") -> dict[str, Any]:
        """
        JVM 힙 메모리 사용률 조회

        Args:
            job: 대상 job 이름

        Returns:
            힙 사용률 (0-1)
        """
        query = (
            f'sum(jvm_memory_used_bytes{{job="{job}",area="heap"}}) / '
            f'sum(jvm_memory_max_bytes{{job="{job}",area="heap"}})'
        )
        return await self.query(query)

    async def get_targets_health(self) -> dict[str, Any]:
        """
        모든 타겟의 상태 조회

        Returns:
            up 메트릭 (1=정상, 0=비정상)
        """
        return await self.query("up")

    async def get_alerts(self) -> dict[str, Any]:
        """
        현재 발생한 알림 조회

        Returns:
            Prometheus alerts API 응답
        """
        client = await self._get_client()

        try:
            response = await client.get(f"{self.base_url}/api/v1/alerts")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Failed to get alerts: {e}")
            raise

    async def collect_all_metrics(self, job: str = "spring-app") -> dict[str, Any]:
        """
        모든 주요 메트릭 수집

        Args:
            job: 대상 job 이름

        Returns:
            모든 메트릭 데이터를 담은 딕셔너리
        """
        metrics = {}

        try:
            cpu = await self.get_cpu_usage(job)
            metrics["cpu_usage"] = self._extract_value(cpu)
        except Exception as e:
            logger.warning(f"Failed to get CPU usage: {e}")
            metrics["cpu_usage"] = None

        try:
            memory = await self.get_memory_usage(job)
            metrics["memory_bytes"] = self._extract_value(memory)
        except Exception as e:
            logger.warning(f"Failed to get memory usage: {e}")
            metrics["memory_bytes"] = None

        try:
            request_rate = await self.get_http_request_rate(job)
            metrics["http_request_rate"] = self._extract_value(request_rate)
        except Exception as e:
            logger.warning(f"Failed to get HTTP request rate: {e}")
            metrics["http_request_rate"] = None

        try:
            error_rate = await self.get_http_error_rate(job)
            metrics["http_error_rate"] = self._extract_value(error_rate)
        except Exception as e:
            logger.warning(f"Failed to get HTTP error rate: {e}")
            metrics["http_error_rate"] = None

        try:
            heap = await self.get_jvm_heap_usage(job)
            metrics["jvm_heap_usage"] = self._extract_value(heap)
        except Exception as e:
            logger.warning(f"Failed to get JVM heap usage: {e}")
            metrics["jvm_heap_usage"] = None

        try:
            targets = await self.get_targets_health()
            metrics["targets_health"] = self._extract_all_values(targets)
        except Exception as e:
            logger.warning(f"Failed to get targets health: {e}")
            metrics["targets_health"] = None

        metrics["collected_at"] = datetime.utcnow().isoformat()
        return metrics

    @staticmethod
    def _extract_value(response: dict[str, Any]) -> float | None:
        """응답에서 단일 값 추출"""
        if response.get("status") != "success":
            return None

        result = response.get("data", {}).get("result", [])
        if not result:
            return None

        value = result[0].get("value", [])
        if len(value) < 2:
            return None

        try:
            return float(value[1])
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _extract_all_values(response: dict[str, Any]) -> list[dict[str, Any]]:
        """응답에서 모든 값 추출"""
        if response.get("status") != "success":
            return []

        result = response.get("data", {}).get("result", [])
        extracted = []

        for item in result:
            metric = item.get("metric", {})
            value = item.get("value", [])

            if len(value) >= 2:
                try:
                    extracted.append({
                        "metric": metric,
                        "value": float(value[1]),
                        "timestamp": value[0]
                    })
                except (ValueError, TypeError):
                    continue

        return extracted
