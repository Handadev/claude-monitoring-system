"""
Level 2: Alertmanager webhook integration tests
Tests that Prometheus alerts are routed through Alertmanager
"""
import pytest
import httpx
from conftest import TestConfig


@pytest.mark.integration
class TestAlertmanagerReady:
    """Test Alertmanager service readiness"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.alertmanager_url = config.ALERTMANAGER_URL

    async def test_alertmanager_is_ready(self):
        """Test Alertmanager is ready"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/-/ready")
            assert response.status_code == 200, \
                "Alertmanager should be ready"

    async def test_alertmanager_is_healthy(self):
        """Test Alertmanager is healthy"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/-/healthy")
            assert response.status_code == 200, \
                "Alertmanager should be healthy"


@pytest.mark.integration
class TestAlertmanagerConfig:
    """Test Alertmanager configuration"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.alertmanager_url = config.ALERTMANAGER_URL

    async def test_config_is_loaded(self):
        """Test configuration is loaded"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/api/v2/status")
            assert response.status_code == 200

            data = response.json()
            config_status = data.get("config", {})
            assert config_status.get("original") is not None, \
                "Configuration should be loaded"

    async def test_receivers_configured(self):
        """Test receivers are configured"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/api/v2/receivers")
            assert response.status_code == 200

            receivers = response.json()
            assert len(receivers) > 0, \
                "At least one receiver should be configured"

    async def test_monitor_agent_receiver_exists(self):
        """Test monitor-agent receiver is configured"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/api/v2/receivers")
            assert response.status_code == 200

            receivers = response.json()
            receiver_names = [r.get("name") for r in receivers]

            assert "monitor-agent" in receiver_names, \
                "monitor-agent receiver should be configured"


@pytest.mark.integration
class TestAlertmanagerAlerts:
    """Test alert handling in Alertmanager"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.alertmanager_url = config.ALERTMANAGER_URL
        self.prometheus_url = config.PROMETHEUS_URL

    async def test_can_receive_alerts(self):
        """Test Alertmanager can receive alerts via API"""
        alert_payload = [
            {
                "labels": {
                    "alertname": "TestAlert",
                    "severity": "info",
                    "job": "e2e-test"
                },
                "annotations": {
                    "summary": "Test alert from E2E test"
                },
                "generatorURL": "http://localhost:9090/test"
            }
        ]

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self.alertmanager_url}/api/v2/alerts",
                json=alert_payload
            )
            assert response.status_code == 200, \
                "Alertmanager should accept alerts"

    async def test_alerts_api_accessible(self):
        """Test alerts API is accessible"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/api/v2/alerts")
            assert response.status_code == 200, \
                "Alerts API should be accessible"

    async def test_prometheus_alertmanager_connection(self):
        """Test Prometheus is connected to Alertmanager"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Check Prometheus alertmanagers config
            response = await client.get(f"{self.prometheus_url}/api/v1/alertmanagers")
            assert response.status_code == 200

            data = response.json()
            assert data.get("status") == "success"

            alertmanagers = data.get("data", {}).get("activeAlertmanagers", [])
            assert len(alertmanagers) > 0, \
                "Prometheus should have active Alertmanager connection"


@pytest.mark.integration
class TestAlertRouting:
    """Test alert routing configuration"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.alertmanager_url = config.ALERTMANAGER_URL

    async def test_route_configuration_exists(self):
        """Test route configuration exists"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/api/v2/status")
            assert response.status_code == 200

            data = response.json()
            config_str = data.get("config", {}).get("original", "")

            assert "route:" in config_str, \
                "Route configuration should exist"

    async def test_group_by_configuration(self):
        """Test group_by configuration exists"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/api/v2/status")
            assert response.status_code == 200

            data = response.json()
            config_str = data.get("config", {}).get("original", "")

            assert "group_by:" in config_str, \
                "group_by configuration should exist"

    async def test_silences_api_accessible(self):
        """Test silences API is accessible"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.alertmanager_url}/api/v2/silences")
            assert response.status_code == 200, \
                "Silences API should be accessible"
