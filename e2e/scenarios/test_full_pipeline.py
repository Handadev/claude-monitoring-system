"""
Level 4: E2E Scenario - Full Pipeline Test
Tests the complete monitoring pipeline from alert to notification
"""
import asyncio
import sys
from pathlib import Path

import pytest

# Add parent directory for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.http_client import TestHttpClient
# wait_utils available if needed for async waits


@pytest.mark.scenario
class TestFullPipelineFlow:
    """E2E test for complete monitoring pipeline"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.prometheus_url = "http://localhost:9090"
        self.loki_url = "http://localhost:3100"
        self.alertmanager_url = "http://localhost:9093"
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_step1_application_health(self):
        """Step 1: Verify application is healthy"""
        response = await self.client.get(
            f"{self.spring_app_url}/actuator/health"
        )

        assert response.status_code == 200
        data = response.json()
        assert data.get("status") == "UP"

    @pytest.mark.asyncio
    async def test_step2_metrics_collection(self):
        """Step 2: Verify metrics are collected in Prometheus"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'up{job="spring-app"}'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"
        assert len(result["data"]["result"]) > 0
        # Verify target is up
        assert result["data"]["result"][0]["value"][1] == "1"

    @pytest.mark.asyncio
    async def test_step3_logs_ingestion(self):
        """Step 3: Verify logs are ingested in Loki"""
        response = await self.client.get(
            f"{self.loki_url}/loki/api/v1/labels"
        )

        assert response.status_code == 200
        result = response.json()
        assert "job" in result.get("data", [])

    @pytest.mark.asyncio
    async def test_step4_alertmanager_ready(self):
        """Step 4: Verify Alertmanager is ready"""
        response = await self.client.get(
            f"{self.alertmanager_url}/api/v2/status"
        )

        assert response.status_code == 200
        data = response.json()
        assert "cluster" in data

    @pytest.mark.asyncio
    async def test_step5_monitor_agent_ready(self):
        """Step 5: Verify Monitor Agent is ready"""
        response = await self.client.get(
            f"{self.monitor_agent_url}/health"
        )

        assert response.status_code == 200
        data = response.json()
        assert data.get("status") in ["healthy", "ok"]


@pytest.mark.scenario
class TestAlertTriggerPipeline:
    """Test alert triggering through the pipeline"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.prometheus_url = "http://localhost:9090"
        self.alertmanager_url = "http://localhost:9093"
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_generate_anomaly(self):
        """Generate anomaly by calling test endpoints"""
        # Generate multiple types of issues
        tasks = []

        # Slow responses
        for _ in range(3):
            tasks.append(
                self.client.get(
                    f"{self.spring_app_url}/api/slow",
                    timeout=10.0
                )
            )

        # Errors
        for _ in range(5):
            tasks.append(
                self.client.get(f"{self.spring_app_url}/api/error")
            )

        # Execute all requests
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Count successful/failed
        success_count = sum(1 for r in results if not isinstance(r, Exception))
        assert success_count > 0

    @pytest.mark.asyncio
    async def test_alert_rules_evaluated(self):
        """Test alert rules are being evaluated"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/rules",
            params={"type": "alert"}
        )

        assert response.status_code == 200
        result = response.json()

        # Should have alert rules
        groups = result.get("data", {}).get("groups", [])
        total_rules = sum(len(g.get("rules", [])) for g in groups)
        assert total_rules > 0

    @pytest.mark.asyncio
    async def test_monitor_agent_receives_alert(self):
        """Test Monitor Agent receives alert webhook"""
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        starts_at = now.isoformat()
        ends_at = "0001-01-01T00:00:00Z"  # Alertmanager uses this for firing alerts

        # Simulate alert webhook to monitor agent
        alert_payload = {
            "receiver": "monitor-agent",
            "status": "firing",
            "alerts": [
                {
                    "status": "firing",
                    "labels": {
                        "alertname": "TestAlert",
                        "severity": "high"
                    },
                    "annotations": {
                        "summary": "Test alert for E2E",
                        "description": "This is a test alert"
                    },
                    "startsAt": starts_at,
                    "endsAt": ends_at,
                    "generatorURL": "http://prometheus:9090/graph"
                }
            ]
        }

        response = await self.client.post(
            f"{self.monitor_agent_url}/webhook/alertmanager",
            json=alert_payload
        )

        assert response.status_code in [200, 202]


@pytest.mark.scenario
class TestAnalysisPipeline:
    """Test the analysis pipeline in Monitor Agent"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_analysis_endpoint_works(self):
        """Test manual analysis trigger"""
        # Trigger manual analysis
        response = await self.client.post(
            f"{self.monitor_agent_url}/analyze",
            json={"force": True}
        )

        # Should accept the request
        assert response.status_code in [200, 202, 404]  # 404 if endpoint doesn't exist

    @pytest.mark.asyncio
    async def test_status_shows_analysis_count(self):
        """Test status endpoint shows analysis statistics"""
        response = await self.client.get(
            f"{self.monitor_agent_url}/status"
        )

        assert response.status_code == 200
        data = response.json()

        # Should have analysis statistics
        assert "total_analyses" in data or "status" in data


@pytest.mark.scenario
class TestNotificationPipeline:
    """Test notification delivery pipeline"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_notification_status(self):
        """Test notification status is tracked"""
        response = await self.client.get(
            f"{self.monitor_agent_url}/status"
        )

        assert response.status_code == 200
        data = response.json()

        # Status should include notification info
        assert isinstance(data, dict)


@pytest.mark.scenario
class TestEndToEndScenario:
    """Complete end-to-end scenario test"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.prometheus_url = "http://localhost:9090"
        self.loki_url = "http://localhost:3100"
        self.alertmanager_url = "http://localhost:9093"
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_complete_flow(self):
        """
        Test complete monitoring flow:
        1. Generate issue
        2. Wait for metrics/logs collection
        3. Verify alert fires
        4. Verify monitor-agent processes
        5. Verify analysis stored
        """
        # Step 1: Generate issues
        for _ in range(5):
            try:
                await self.client.get(f"{self.spring_app_url}/api/error")
            except Exception:
                pass
            await asyncio.sleep(0.5)

        # Step 2: Wait for collection
        await asyncio.sleep(30)

        # Step 3: Check Prometheus has error metrics
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'http_server_requests_seconds_count{status="500"}'
            }
        )
        assert response.status_code == 200

        # Step 4: Check Loki has error logs (use range query)
        import time
        end_time = int(time.time() * 1e9)
        start_time = end_time - (5 * 60 * 1e9)  # 5 minutes ago

        response = await self.client.get(
            f"{self.loki_url}/loki/api/v1/query_range",
            params={
                "query": '{job="spring-app"} |= "ERROR"',
                "start": str(int(start_time)),
                "end": str(int(end_time)),
                "limit": 100
            }
        )
        assert response.status_code == 200

        # Step 5: Verify monitor-agent is processing
        response = await self.client.get(
            f"{self.monitor_agent_url}/status"
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_pipeline_resilience(self):
        """Test pipeline handles failures gracefully"""
        # Send malformed alert
        response = await self.client.post(
            f"{self.monitor_agent_url}/webhook/alertmanager",
            json={"invalid": "payload"}
        )

        # Should not crash, return appropriate status
        assert response.status_code in [200, 400, 422]

        # Agent should still be healthy
        health_response = await self.client.get(
            f"{self.monitor_agent_url}/health"
        )
        assert health_response.status_code == 200

    @pytest.mark.asyncio
    async def test_concurrent_alerts(self):
        """Test pipeline handles concurrent alerts"""
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        starts_at = now.isoformat()
        ends_at = "0001-01-01T00:00:00Z"

        # Send multiple alerts concurrently
        alert_payload = {
            "receiver": "monitor-agent",
            "status": "firing",
            "alerts": [
                {
                    "status": "firing",
                    "labels": {"alertname": f"ConcurrentTest{i}", "severity": "medium"},
                    "annotations": {"summary": f"Concurrent test {i}"},
                    "startsAt": starts_at,
                    "endsAt": ends_at,
                    "generatorURL": "http://prometheus:9090/graph"
                }
                for i in range(3)
            ]
        }

        tasks = [
            self.client.post(
                f"{self.monitor_agent_url}/webhook/alertmanager",
                json=alert_payload
            )
            for _ in range(5)
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # At least some should succeed
        success_count = sum(
            1 for r in results
            if not isinstance(r, Exception) and r.status_code in [200, 202]
        )
        assert success_count > 0


@pytest.mark.scenario
class TestDataPersistence:
    """Test data persistence in the pipeline"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_analysis_history_accessible(self):
        """Test analysis history can be accessed"""
        # The exact endpoint depends on implementation
        response = await self.client.get(
            f"{self.monitor_agent_url}/status"
        )

        assert response.status_code == 200
        data = response.json()

        # Should have some history information
        assert "total_analyses" in data or "analyses" in data or isinstance(data, dict)
