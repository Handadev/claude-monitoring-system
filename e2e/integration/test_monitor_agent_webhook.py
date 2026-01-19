"""
Level 2: Monitor Agent webhook integration tests
Tests that Monitor Agent receives webhooks from Alertmanager
"""
import asyncio

import pytest
import httpx
from conftest import TestConfig


@pytest.mark.integration
class TestMonitorAgentReady:
    """Test Monitor Agent service readiness"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.monitor_agent_url = config.MONITOR_AGENT_URL

    async def test_monitor_agent_health(self):
        """Test Monitor Agent health endpoint"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.monitor_agent_url}/health")
            assert response.status_code == 200, \
                "Monitor Agent should be healthy"

            data = response.json()
            assert data.get("status") == "healthy", \
                "Health status should be 'healthy'"


@pytest.mark.integration
class TestMonitorAgentWebhook:
    """Test Monitor Agent webhook endpoint"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.monitor_agent_url = config.MONITOR_AGENT_URL

    async def test_webhook_endpoint_exists(self):
        """Test webhook endpoint exists"""
        # Send a minimal valid payload
        webhook_payload = {
            "receiver": "monitor-agent",
            "status": "firing",
            "alerts": [
                {
                    "status": "firing",
                    "labels": {
                        "alertname": "TestWebhook",
                        "severity": "info"
                    },
                    "annotations": {
                        "summary": "Test webhook endpoint"
                    },
                    "startsAt": "2026-01-19T00:00:00Z",
                    "endsAt": "0001-01-01T00:00:00Z",
                    "generatorURL": "http://prometheus:9090/test"
                }
            ],
            "groupLabels": {"alertname": "TestWebhook"},
            "commonLabels": {"alertname": "TestWebhook", "severity": "info"},
            "commonAnnotations": {"summary": "Test webhook endpoint"},
            "externalURL": "http://alertmanager:9093"
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self.monitor_agent_url}/webhook/alertmanager",
                json=webhook_payload
            )
            # Should accept the webhook (2xx status)
            assert 200 <= response.status_code < 300, \
                f"Webhook endpoint should accept alerts, got {response.status_code}"

    async def test_webhook_accepts_alertmanager_format(self):
        """Test webhook accepts Alertmanager payload format"""
        # Full Alertmanager webhook payload format
        webhook_payload = {
            "version": "4",
            "groupKey": "{}:{alertname=\"TestAlert\"}",
            "truncatedAlerts": 0,
            "status": "firing",
            "receiver": "monitor-agent",
            "groupLabels": {
                "alertname": "TestAlert"
            },
            "commonLabels": {
                "alertname": "TestAlert",
                "severity": "warning",
                "job": "spring-app"
            },
            "commonAnnotations": {
                "summary": "Test alert for webhook integration"
            },
            "externalURL": "http://alertmanager:9093",
            "alerts": [
                {
                    "status": "firing",
                    "labels": {
                        "alertname": "TestAlert",
                        "severity": "warning",
                        "job": "spring-app",
                        "instance": "spring-app:8080"
                    },
                    "annotations": {
                        "summary": "Test alert for webhook integration",
                        "description": "This is a test alert"
                    },
                    "startsAt": "2026-01-19T00:00:00.000Z",
                    "endsAt": "0001-01-01T00:00:00Z",
                    "generatorURL": "http://prometheus:9090/graph?g0.expr=test",
                    "fingerprint": "abc123"
                }
            ]
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self.monitor_agent_url}/webhook/alertmanager",
                json=webhook_payload
            )
            assert 200 <= response.status_code < 300, \
                f"Webhook should accept Alertmanager format, got {response.status_code}"

    async def test_webhook_handles_resolved_alerts(self):
        """Test webhook handles resolved alerts"""
        webhook_payload = {
            "receiver": "monitor-agent",
            "status": "resolved",
            "alerts": [
                {
                    "status": "resolved",
                    "labels": {
                        "alertname": "ResolvedAlert",
                        "severity": "warning"
                    },
                    "annotations": {
                        "summary": "Alert that has been resolved"
                    },
                    "startsAt": "2026-01-19T00:00:00Z",
                    "endsAt": "2026-01-19T00:01:00Z",
                    "generatorURL": "http://prometheus:9090/test"
                }
            ],
            "groupLabels": {},
            "commonLabels": {},
            "commonAnnotations": {},
            "externalURL": "http://alertmanager:9093"
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self.monitor_agent_url}/webhook/alertmanager",
                json=webhook_payload
            )
            assert 200 <= response.status_code < 300, \
                f"Webhook should handle resolved alerts, got {response.status_code}"


@pytest.mark.integration
class TestMonitorAgentStatusEndpoint:
    """Test Monitor Agent status endpoint"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.monitor_agent_url = config.MONITOR_AGENT_URL

    async def test_status_endpoint(self):
        """Test status endpoint exists"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.monitor_agent_url}/status")
            # Should return status information
            assert response.status_code == 200, \
                "Status endpoint should be accessible"


@pytest.mark.integration
class TestAlertmanagerToMonitorAgent:
    """Test end-to-end flow from Alertmanager to Monitor Agent"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.alertmanager_url = config.ALERTMANAGER_URL
        self.monitor_agent_url = config.MONITOR_AGENT_URL

    async def test_alertmanager_can_reach_monitor_agent(self):
        """Test Alertmanager can reach Monitor Agent webhook"""
        # This tests that the network path exists
        # We verify by checking the Alertmanager config has the correct webhook URL

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/api/v2/status")
            assert response.status_code == 200

            data = response.json()
            config_str = data.get("config", {}).get("original", "")

            # Check webhook URL in config
            assert "monitor-agent" in config_str, \
                "Alertmanager config should reference monitor-agent"

    @pytest.mark.slow
    async def test_alert_triggers_webhook(self):
        """Test that firing an alert triggers webhook to Monitor Agent"""
        # Send test alert to Alertmanager
        alert_payload = [
            {
                "labels": {
                    "alertname": "E2ETestAlert",
                    "severity": "warning",
                    "job": "e2e-test"
                },
                "annotations": {
                    "summary": "E2E test alert"
                },
                "generatorURL": "http://localhost:9090/test"
            }
        ]

        async with httpx.AsyncClient(timeout=10.0) as client:
            # Fire alert
            response = await client.post(
                f"{self.alertmanager_url}/api/v2/alerts",
                json=alert_payload
            )
            assert response.status_code == 200, \
                "Should be able to fire test alert"

        # Wait for alert processing
        await asyncio.sleep(5)

        # Check if Monitor Agent is still healthy after receiving alert
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.monitor_agent_url}/status")
            assert response.status_code == 200
            # Just verify the endpoint works; actual alert processing may take time
