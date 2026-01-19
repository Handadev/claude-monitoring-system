"""
Level 3: Notifier module functional tests
Tests for Slack and Webhook notifiers
"""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Add monitor-agent src to path for imports
MONITOR_AGENT_SRC = Path(__file__).parent.parent.parent / "monitor-agent" / "src"
sys.path.insert(0, str(MONITOR_AGENT_SRC))


@pytest.mark.functional
class TestSlackNotifier:
    """Test SlackNotifier functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from notifiers.slack import SlackNotifier
        self.notifier = SlackNotifier(webhook_url="https://hooks.slack.com/test")

    def test_notifier_initialization(self):
        """Test notifier initializes correctly"""
        assert self.notifier is not None
        assert self.notifier.webhook_url == "https://hooks.slack.com/test"

    def test_notifier_has_send_method(self):
        """Test notifier has send method"""
        assert hasattr(self.notifier, "send")
        assert callable(self.notifier.send)

    def test_notifier_has_build_message_method(self):
        """Test notifier has build_message method"""
        assert hasattr(self.notifier, "build_message")
        assert callable(self.notifier.build_message)

    def test_severity_emoji_mapping(self):
        """Test severity emoji mapping exists"""
        assert hasattr(self.notifier, "SEVERITY_EMOJI")
        assert "critical" in self.notifier.SEVERITY_EMOJI
        assert "high" in self.notifier.SEVERITY_EMOJI


@pytest.mark.functional
class TestSlackNotifierMessages:
    """Test SlackNotifier message formatting"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from notifiers.slack import SlackNotifier
        self.notifier = SlackNotifier(webhook_url="https://hooks.slack.com/test")

    def test_build_message_returns_blocks(self):
        """Test build_message returns Block Kit format"""
        message = self.notifier.build_message(
            severity="high",
            summary="High error rate detected",
            root_cause="Database connection pool exhausted",
            recommendations=[
                {"action": "Increase pool size", "priority": "high"},
                {"action": "Check database", "priority": "medium"}
            ]
        )

        assert message is not None
        assert "blocks" in message
        assert isinstance(message["blocks"], list)

    def test_build_message_includes_severity(self):
        """Test message includes severity"""
        message = self.notifier.build_message(
            severity="critical",
            summary="Critical alert",
            root_cause="Test cause",
            recommendations=[]
        )

        # Check blocks contain severity
        message_str = str(message)
        assert "CRITICAL" in message_str.upper()

    def test_build_message_includes_recommendations(self):
        """Test message includes recommendations"""
        message = self.notifier.build_message(
            severity="medium",
            summary="Test alert",
            root_cause="Test cause",
            recommendations=[
                {"action": "Fix the issue", "priority": "high"}
            ]
        )

        message_str = str(message)
        assert "Fix the issue" in message_str


@pytest.mark.functional
class TestSlackNotifierSend:
    """Test SlackNotifier send functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from notifiers.slack import SlackNotifier
        self.notifier = SlackNotifier(
            webhook_url="https://hooks.slack.com/test",
            cooldown_minutes=30
        )

    @pytest.mark.asyncio
    async def test_send_with_mock(self):
        """Test send with mocked HTTP client"""
        from notifiers.slack import NotificationResult

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "ok"

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response

            result = await self.notifier.send(
                severity="medium",
                summary="Slow response time",
                root_cause="Heavy query",
                recommendations=[{"action": "Optimize query", "priority": "high"}],
                skip_cooldown=True
            )

            assert isinstance(result, NotificationResult)

    @pytest.mark.asyncio
    async def test_send_returns_notification_result(self):
        """Test send returns NotificationResult"""
        from notifiers.slack import NotificationResult

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "ok"

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response

            result = await self.notifier.send(
                severity="low",
                summary="Test",
                root_cause="Test cause",
                recommendations=[],
                skip_cooldown=True
            )

            assert isinstance(result, NotificationResult)
            assert hasattr(result, "success")
            assert hasattr(result, "message")


@pytest.mark.functional
class TestSlackNotifierCooldown:
    """Test SlackNotifier cooldown functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from notifiers.slack import SlackNotifier
        self.notifier = SlackNotifier(
            webhook_url="https://hooks.slack.com/test",
            cooldown_minutes=30
        )

    @pytest.mark.asyncio
    async def test_cooldown_skips_duplicate(self):
        """Test cooldown prevents duplicate alerts"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "ok"

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response

            # First send
            result1 = await self.notifier.send(
                severity="high",
                summary="Same alert",
                root_cause="Same cause",
                recommendations=[]
            )

            # Second send (should be skipped due to cooldown)
            result2 = await self.notifier.send(
                severity="high",
                summary="Same alert",
                root_cause="Same cause",
                recommendations=[]
            )

            # Second should be skipped
            assert result2.skipped is True


@pytest.mark.functional
class TestWebhookNotifier:
    """Test WebhookNotifier functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from notifiers.webhook import WebhookNotifier
        self.notifier = WebhookNotifier(webhook_url="http://localhost:9997/alert")

    def test_notifier_initialization(self):
        """Test notifier initializes correctly"""
        assert self.notifier is not None

    def test_notifier_has_send_method(self):
        """Test notifier has send method"""
        assert hasattr(self.notifier, "send")
        assert callable(self.notifier.send)

    @pytest.mark.asyncio
    async def test_send_with_mock(self):
        """Test send with mocked HTTP client"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "received"}

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response

            # WebhookNotifier.send has specific signature
            result = await self.notifier.send(
                severity="high",
                summary="Test alert",
                root_cause="Test cause",
                evidence=["Evidence 1"],
                impact={"current": "High", "potential": "Critical"},
                recommendations=[{"action": "Fix", "priority": "high", "reason": "Critical"}],
                alert_message="Alert message",
                follow_up="Follow up action"
            )

            # Check result
            assert result is not None


@pytest.mark.functional
class TestNotifierConfiguration:
    """Test notifier configuration"""

    def test_slack_notifier_accepts_cooldown(self):
        """Test SlackNotifier accepts cooldown parameter"""
        from notifiers.slack import SlackNotifier

        notifier = SlackNotifier(
            webhook_url="https://hooks.slack.com/test",
            cooldown_minutes=60
        )

        assert notifier.cooldown_minutes == 60

    def test_slack_notifier_accepts_timeout(self):
        """Test SlackNotifier accepts timeout parameter"""
        from notifiers.slack import SlackNotifier

        notifier = SlackNotifier(
            webhook_url="https://hooks.slack.com/test",
            timeout=30.0
        )

        assert notifier.timeout == 30.0

    def test_webhook_notifier_accepts_timeout(self):
        """Test WebhookNotifier accepts timeout parameter"""
        from notifiers.webhook import WebhookNotifier

        notifier = WebhookNotifier(
            webhook_url="http://example.com/webhook",
            timeout=30.0
        )

        assert notifier.timeout == 30.0

    def test_notification_result_to_dict(self):
        """Test NotificationResult to_dict method"""
        from notifiers.slack import NotificationResult

        result = NotificationResult(
            success=True,
            message="Sent successfully",
            skipped=False,
            cooldown_remaining=None
        )

        result_dict = result.to_dict()

        assert isinstance(result_dict, dict)
        assert result_dict["success"] is True
        assert result_dict["skipped"] is False
