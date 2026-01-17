"""Notifiers - 알림 전송 모듈

알림 채널:
- Slack: Block Kit 형식의 메시지 전송
- Webhook: JSON 형식의 분석 결과 전송

중복 알림 방지를 위한 쿨다운 기능 제공 (기본 30분)
"""

from notifiers.slack import NotificationResult, SlackNotifier
from notifiers.webhook import WebhookNotifier, WebhookResult

__all__ = [
    "SlackNotifier",
    "WebhookNotifier",
    "NotificationResult",
    "WebhookResult",
]
