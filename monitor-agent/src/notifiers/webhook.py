"""WebhookNotifier - 커스텀 Webhook을 통한 알림 전송

JSON 형식의 분석 결과를 커스텀 Webhook URL로 전송합니다.
Slack과 동일하게 중복 알림 방지를 위한 쿨다운 기능을 제공합니다.
"""

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class WebhookResult:
    """Webhook 전송 결과"""
    success: bool
    message: str
    status_code: Optional[int] = None
    response_body: Optional[str] = None
    skipped: bool = False
    cooldown_remaining: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "success": self.success,
            "message": self.message,
            "status_code": self.status_code,
            "response_body": self.response_body,
            "skipped": self.skipped,
            "cooldown_remaining": self.cooldown_remaining,
        }


class WebhookNotifier:
    """커스텀 Webhook 알림 전송기

    분석 결과를 JSON 형식으로 커스텀 Webhook URL로 전송합니다.
    외부 시스템과의 연동에 사용됩니다.
    """

    def __init__(
        self,
        webhook_url: Optional[str] = None,
        cooldown_minutes: int = 30,
        timeout: float = 10.0,
        headers: Optional[dict[str, str]] = None,
    ):
        """알림기 초기화

        Args:
            webhook_url: 커스텀 Webhook URL
            cooldown_minutes: 동일 알림 쿨다운 시간 (분)
            timeout: HTTP 요청 타임아웃 (초)
            headers: 추가 HTTP 헤더
        """
        self.webhook_url = webhook_url
        self.cooldown_minutes = cooldown_minutes
        self.timeout = timeout
        self.headers = headers or {}
        self._cooldown_cache: dict[str, datetime] = {}
        self._client: Optional[httpx.AsyncClient] = None

        logger.info(
            f"WebhookNotifier initialized - cooldown: {cooldown_minutes}min, "
            f"webhook configured: {webhook_url is not None}"
        )

    async def _get_client(self) -> httpx.AsyncClient:
        """HTTP 클라이언트 가져오기 (lazy initialization)"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    def _generate_alert_hash(self, payload: dict[str, Any]) -> str:
        """알림 해시 생성 (중복 감지용)

        Args:
            payload: 전송할 페이로드

        Returns:
            해시 문자열
        """
        # 주요 필드로 해시 생성
        key_fields = [
            payload.get("severity", ""),
            payload.get("summary", ""),
            payload.get("root_cause", ""),
        ]
        content = ":".join(str(f) for f in key_fields)
        return hashlib.md5(content.encode()).hexdigest()

    def _is_in_cooldown(self, alert_hash: str) -> tuple[bool, Optional[int]]:
        """쿨다운 상태 확인

        Args:
            alert_hash: 알림 해시

        Returns:
            (쿨다운 중 여부, 남은 시간(초))
        """
        if alert_hash not in self._cooldown_cache:
            return False, None

        last_sent = self._cooldown_cache[alert_hash]
        cooldown_end = last_sent + timedelta(minutes=self.cooldown_minutes)
        now = datetime.now()

        if now < cooldown_end:
            remaining = int((cooldown_end - now).total_seconds())
            return True, remaining

        del self._cooldown_cache[alert_hash]
        return False, None

    def _update_cooldown(self, alert_hash: str) -> None:
        """쿨다운 캐시 업데이트

        Args:
            alert_hash: 알림 해시
        """
        self._cooldown_cache[alert_hash] = datetime.now()

    def build_payload(
        self,
        severity: str,
        summary: str,
        root_cause: str,
        evidence: list[str],
        impact: dict[str, str],
        recommendations: list[dict[str, str]],
        alert_message: str,
        follow_up: str,
        metrics_snapshot: Optional[dict[str, Any]] = None,
        logs_snapshot: Optional[list[dict[str, Any]]] = None,
        timestamp: Optional[str] = None,
    ) -> dict[str, Any]:
        """Webhook 페이로드 생성

        Args:
            severity: 심각도
            summary: 상황 요약
            root_cause: 추정 원인
            evidence: 근거 목록
            impact: 영향 정보
            recommendations: 권장 조치 목록
            alert_message: 알림 메시지
            follow_up: 후속 조치
            metrics_snapshot: 메트릭 스냅샷
            logs_snapshot: 로그 스냅샷
            timestamp: 발생 시간

        Returns:
            전송할 페이로드 딕셔너리
        """
        return {
            "event_type": "anomaly_detected",
            "timestamp": timestamp or datetime.utcnow().isoformat(),
            "severity": severity,
            "summary": summary,
            "analysis": {
                "root_cause": root_cause,
                "evidence": evidence,
                "impact": impact,
                "recommendations": recommendations,
                "follow_up": follow_up,
            },
            "alert_message": alert_message,
            "context": {
                "metrics": metrics_snapshot,
                "logs": logs_snapshot,
            },
            "source": "monitor-agent",
            "version": "1.0.0",
        }

    async def send(
        self,
        severity: str,
        summary: str,
        root_cause: str,
        evidence: list[str],
        impact: dict[str, str],
        recommendations: list[dict[str, str]],
        alert_message: str,
        follow_up: str,
        metrics_snapshot: Optional[dict[str, Any]] = None,
        logs_snapshot: Optional[list[dict[str, Any]]] = None,
        timestamp: Optional[str] = None,
        skip_cooldown: bool = False,
    ) -> WebhookResult:
        """알림 전송

        Args:
            severity: 심각도
            summary: 요약
            root_cause: 원인
            evidence: 근거
            impact: 영향
            recommendations: 권장 조치
            alert_message: 알림 메시지
            follow_up: 후속 조치
            metrics_snapshot: 메트릭 스냅샷
            logs_snapshot: 로그 스냅샷
            timestamp: 발생 시간
            skip_cooldown: 쿨다운 무시 여부

        Returns:
            WebhookResult: 전송 결과
        """
        # Webhook URL 확인
        if not self.webhook_url:
            logger.warning("Custom webhook URL not configured")
            return WebhookResult(
                success=False,
                message="Webhook URL not configured"
            )

        # 페이로드 생성
        payload = self.build_payload(
            severity=severity,
            summary=summary,
            root_cause=root_cause,
            evidence=evidence,
            impact=impact,
            recommendations=recommendations,
            alert_message=alert_message,
            follow_up=follow_up,
            metrics_snapshot=metrics_snapshot,
            logs_snapshot=logs_snapshot,
            timestamp=timestamp,
        )

        # 쿨다운 확인
        if not skip_cooldown:
            alert_hash = self._generate_alert_hash(payload)
            in_cooldown, remaining = self._is_in_cooldown(alert_hash)
            if in_cooldown:
                logger.info(
                    f"Skipping webhook notification due to cooldown ({remaining}s remaining)"
                )
                return WebhookResult(
                    success=True,
                    message="Notification skipped (cooldown)",
                    skipped=True,
                    cooldown_remaining=remaining
                )

        # 전송
        try:
            client = await self._get_client()

            # 헤더 설정
            request_headers = {"Content-Type": "application/json"}
            request_headers.update(self.headers)

            response = await client.post(
                self.webhook_url,
                json=payload,
                headers=request_headers,
            )

            # 2xx 응답은 성공으로 처리
            if 200 <= response.status_code < 300:
                # 쿨다운 업데이트
                if not skip_cooldown:
                    self._update_cooldown(alert_hash)

                logger.info(
                    f"Webhook notification sent successfully "
                    f"(severity: {severity}, status: {response.status_code})"
                )
                return WebhookResult(
                    success=True,
                    message="Notification sent successfully",
                    status_code=response.status_code,
                    response_body=response.text[:500] if response.text else None,
                )
            else:
                logger.error(
                    f"Failed to send webhook notification: {response.status_code} - {response.text}"
                )
                return WebhookResult(
                    success=False,
                    message=f"HTTP {response.status_code}",
                    status_code=response.status_code,
                    response_body=response.text[:500] if response.text else None,
                )

        except httpx.TimeoutException as e:
            logger.error(f"Webhook notification timeout: {e}")
            return WebhookResult(success=False, message=f"Timeout: {e}")
        except httpx.RequestError as e:
            logger.error(f"Webhook notification request error: {e}")
            return WebhookResult(success=False, message=f"Request error: {e}")

    async def send_raw(
        self,
        payload: dict[str, Any],
        skip_cooldown: bool = True,
    ) -> WebhookResult:
        """원시 페이로드 전송

        Args:
            payload: 전송할 JSON 페이로드
            skip_cooldown: 쿨다운 무시 여부 (기본 True)

        Returns:
            WebhookResult: 전송 결과
        """
        if not self.webhook_url:
            return WebhookResult(
                success=False,
                message="Webhook URL not configured"
            )

        # 쿨다운 확인
        if not skip_cooldown:
            alert_hash = self._generate_alert_hash(payload)
            in_cooldown, remaining = self._is_in_cooldown(alert_hash)
            if in_cooldown:
                return WebhookResult(
                    success=True,
                    message="Notification skipped (cooldown)",
                    skipped=True,
                    cooldown_remaining=remaining
                )

        try:
            client = await self._get_client()

            request_headers = {"Content-Type": "application/json"}
            request_headers.update(self.headers)

            response = await client.post(
                self.webhook_url,
                json=payload,
                headers=request_headers,
            )

            if 200 <= response.status_code < 300:
                if not skip_cooldown:
                    alert_hash = self._generate_alert_hash(payload)
                    self._update_cooldown(alert_hash)

                return WebhookResult(
                    success=True,
                    message="Sent successfully",
                    status_code=response.status_code,
                    response_body=response.text[:500] if response.text else None,
                )
            else:
                return WebhookResult(
                    success=False,
                    message=f"HTTP {response.status_code}",
                    status_code=response.status_code,
                    response_body=response.text[:500] if response.text else None,
                )

        except httpx.RequestError as e:
            return WebhookResult(success=False, message=f"Request error: {e}")

    def clear_all_cooldowns(self) -> int:
        """모든 쿨다운 초기화

        Returns:
            초기화된 항목 수
        """
        count = len(self._cooldown_cache)
        self._cooldown_cache.clear()
        return count

    async def close(self) -> None:
        """리소스 정리"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None
        logger.info("WebhookNotifier closed")

    async def __aenter__(self) -> "WebhookNotifier":
        """Context Manager 진입"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context Manager 종료"""
        await self.close()
