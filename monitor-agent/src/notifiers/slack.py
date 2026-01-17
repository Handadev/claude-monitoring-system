"""SlackNotifier - Slack Webhook을 통한 알림 전송

Slack Block Kit 형식의 메시지를 생성하여 Webhook URL로 전송합니다.
중복 알림 방지를 위한 쿨다운 기능을 제공합니다.
"""

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class NotificationResult:
    """알림 전송 결과"""
    success: bool
    message: str
    skipped: bool = False
    cooldown_remaining: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "success": self.success,
            "message": self.message,
            "skipped": self.skipped,
            "cooldown_remaining": self.cooldown_remaining,
        }


class SlackNotifier:
    """Slack Webhook 알림 전송기

    Block Kit 형식의 메시지를 생성하여 Slack Webhook으로 전송합니다.
    동일한 알림의 중복 전송을 방지하기 위한 쿨다운 기능을 제공합니다.
    """

    # 심각도별 이모지
    SEVERITY_EMOJI = {
        "critical": ":rotating_light:",
        "high": ":warning:",
        "medium": ":large_orange_diamond:",
        "low": ":information_source:",
    }

    # 심각도별 색상 (Slack attachment color)
    SEVERITY_COLOR = {
        "critical": "#FF0000",
        "high": "#FFA500",
        "medium": "#FFFF00",
        "low": "#00FF00",
    }

    def __init__(
        self,
        webhook_url: Optional[str] = None,
        cooldown_minutes: int = 30,
        timeout: float = 10.0,
    ):
        """알림기 초기화

        Args:
            webhook_url: Slack Webhook URL
            cooldown_minutes: 동일 알림 쿨다운 시간 (분)
            timeout: HTTP 요청 타임아웃 (초)
        """
        self.webhook_url = webhook_url
        self.cooldown_minutes = cooldown_minutes
        self.timeout = timeout
        self._cooldown_cache: dict[str, datetime] = {}
        self._client: Optional[httpx.AsyncClient] = None

        logger.info(
            f"SlackNotifier initialized - cooldown: {cooldown_minutes}min, "
            f"webhook configured: {webhook_url is not None}"
        )

    async def _get_client(self) -> httpx.AsyncClient:
        """HTTP 클라이언트 가져오기 (lazy initialization)"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    def _generate_alert_hash(
        self,
        severity: str,
        summary: str,
        root_cause: str,
    ) -> str:
        """알림 해시 생성 (중복 감지용)

        Args:
            severity: 심각도
            summary: 요약
            root_cause: 원인

        Returns:
            해시 문자열
        """
        content = f"{severity}:{summary}:{root_cause}"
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

        # 쿨다운 만료, 캐시에서 제거
        del self._cooldown_cache[alert_hash]
        return False, None

    def _update_cooldown(self, alert_hash: str) -> None:
        """쿨다운 캐시 업데이트

        Args:
            alert_hash: 알림 해시
        """
        self._cooldown_cache[alert_hash] = datetime.now()

    def _cleanup_expired_cooldowns(self) -> None:
        """만료된 쿨다운 정리"""
        now = datetime.now()
        expired = [
            h for h, t in self._cooldown_cache.items()
            if now > t + timedelta(minutes=self.cooldown_minutes)
        ]
        for h in expired:
            del self._cooldown_cache[h]

    def build_message(
        self,
        severity: str,
        summary: str,
        root_cause: str,
        recommendations: list[dict[str, str]],
        timestamp: Optional[str] = None,
        alert_message: Optional[str] = None,
    ) -> dict[str, Any]:
        """Slack Block Kit 메시지 생성

        Args:
            severity: 심각도 (low, medium, high, critical)
            summary: 상황 요약
            root_cause: 추정 원인
            recommendations: 권장 조치 목록
            timestamp: 발생 시간 (ISO 형식)
            alert_message: 사용자 정의 알림 메시지

        Returns:
            Slack Block Kit 형식의 메시지 딕셔너리
        """
        emoji = self.SEVERITY_EMOJI.get(severity, ":question:")
        color = self.SEVERITY_COLOR.get(severity, "#808080")
        ts = timestamp or datetime.now().isoformat()

        # 권장 조치 포맷팅
        rec_text = "\n".join(
            f"• [{r.get('priority', 'medium')}] {r.get('action', 'N/A')}"
            for r in recommendations
        ) if recommendations else "없음"

        # 심각도 표시 텍스트
        severity_display = severity.upper()
        if severity == "critical":
            severity_display = f"*{severity_display}*"

        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{emoji} 서버 이상 감지",
                    "emoji": True
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*심각도:*\n{severity_display}"},
                    {"type": "mrkdwn", "text": f"*시간:*\n{ts}"}
                ]
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*요약:* {summary}"}
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*추정 원인:* {root_cause}"}
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*권장 조치:*\n{rec_text}"}
            }
        ]

        # 사용자 정의 알림 메시지가 있으면 추가
        if alert_message:
            blocks.append({
                "type": "context",
                "elements": [
                    {"type": "mrkdwn", "text": f":memo: {alert_message}"}
                ]
            })

        # 구분선 추가
        blocks.append({"type": "divider"})

        return {
            "blocks": blocks,
            "attachments": [
                {
                    "color": color,
                    "blocks": []
                }
            ]
        }

    async def send(
        self,
        severity: str,
        summary: str,
        root_cause: str,
        recommendations: list[dict[str, str]],
        timestamp: Optional[str] = None,
        alert_message: Optional[str] = None,
        skip_cooldown: bool = False,
    ) -> NotificationResult:
        """알림 전송

        Args:
            severity: 심각도
            summary: 요약
            root_cause: 원인
            recommendations: 권장 조치
            timestamp: 발생 시간
            alert_message: 사용자 정의 알림 메시지
            skip_cooldown: 쿨다운 무시 여부

        Returns:
            NotificationResult: 전송 결과
        """
        # Webhook URL 확인
        if not self.webhook_url:
            logger.warning("Slack webhook URL not configured")
            return NotificationResult(
                success=False,
                message="Webhook URL not configured"
            )

        # 쿨다운 확인
        if not skip_cooldown:
            alert_hash = self._generate_alert_hash(severity, summary, root_cause)
            in_cooldown, remaining = self._is_in_cooldown(alert_hash)
            if in_cooldown:
                logger.info(
                    f"Skipping notification due to cooldown ({remaining}s remaining)"
                )
                return NotificationResult(
                    success=True,
                    message="Notification skipped (cooldown)",
                    skipped=True,
                    cooldown_remaining=remaining
                )

        # 메시지 생성
        message = self.build_message(
            severity=severity,
            summary=summary,
            root_cause=root_cause,
            recommendations=recommendations,
            timestamp=timestamp,
            alert_message=alert_message,
        )

        # 전송
        try:
            client = await self._get_client()
            response = await client.post(
                self.webhook_url,
                json=message,
                headers={"Content-Type": "application/json"},
            )

            if response.status_code == 200:
                # 쿨다운 업데이트
                if not skip_cooldown:
                    self._update_cooldown(alert_hash)

                logger.info(f"Slack notification sent successfully (severity: {severity})")
                return NotificationResult(
                    success=True,
                    message="Notification sent successfully"
                )
            else:
                logger.error(
                    f"Failed to send Slack notification: {response.status_code} - {response.text}"
                )
                return NotificationResult(
                    success=False,
                    message=f"HTTP {response.status_code}: {response.text}"
                )

        except httpx.TimeoutException as e:
            logger.error(f"Slack notification timeout: {e}")
            return NotificationResult(success=False, message=f"Timeout: {e}")
        except httpx.RequestError as e:
            logger.error(f"Slack notification request error: {e}")
            return NotificationResult(success=False, message=f"Request error: {e}")

    async def send_raw(self, message: dict[str, Any]) -> NotificationResult:
        """원시 메시지 전송 (Block Kit 형식)

        Args:
            message: Slack Block Kit 형식의 메시지

        Returns:
            NotificationResult: 전송 결과
        """
        if not self.webhook_url:
            return NotificationResult(
                success=False,
                message="Webhook URL not configured"
            )

        try:
            client = await self._get_client()
            response = await client.post(
                self.webhook_url,
                json=message,
                headers={"Content-Type": "application/json"},
            )

            if response.status_code == 200:
                return NotificationResult(success=True, message="Sent successfully")
            else:
                return NotificationResult(
                    success=False,
                    message=f"HTTP {response.status_code}: {response.text}"
                )

        except httpx.RequestError as e:
            return NotificationResult(success=False, message=f"Request error: {e}")

    def clear_cooldown(self, severity: str, summary: str, root_cause: str) -> bool:
        """특정 알림의 쿨다운 초기화

        Args:
            severity: 심각도
            summary: 요약
            root_cause: 원인

        Returns:
            초기화 성공 여부
        """
        alert_hash = self._generate_alert_hash(severity, summary, root_cause)
        if alert_hash in self._cooldown_cache:
            del self._cooldown_cache[alert_hash]
            return True
        return False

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
        logger.info("SlackNotifier closed")

    async def __aenter__(self) -> "SlackNotifier":
        """Context Manager 진입"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context Manager 종료"""
        await self.close()
