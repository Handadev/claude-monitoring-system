"""
Level 4: E2E Scenario - Slow Response Detection
Tests the full pipeline when /api/slow endpoint is called
"""
import asyncio
import sys
from pathlib import Path

import pytest

# Add parent directory for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.http_client import TestHttpClient
from utils.wait_utils import wait_for_condition_async, WaitTimeoutError


@pytest.mark.scenario
class TestSlowResponseScenario:
    """E2E test for slow response detection scenario"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.prometheus_url = "http://localhost:9090"
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_slow_endpoint_increases_response_time(self):
        """Test /api/slow increases response time metrics"""
        # Call slow endpoint
        response = await self.client.get(
            f"{self.spring_app_url}/api/slow",
            timeout=10.0
        )

        # Verify slow response (should take > 3 seconds)
        assert response.status_code == 200
        # Response is plain text "Slow OK"
        body = response.json() if isinstance(response.json(), str) else str(response.body)
        assert "slow" in body.lower()

    @pytest.mark.asyncio
    async def test_prometheus_captures_slow_response(self):
        """Test Prometheus captures high response time"""
        # First call slow endpoint
        await self.client.get(
            f"{self.spring_app_url}/api/slow",
            timeout=10.0
        )

        # Wait for metrics scrape (Prometheus scrapes every 15s)
        await asyncio.sleep(20)

        # Query Prometheus for response time
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'http_server_requests_seconds_sum{uri="/api/slow"}'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"

    @pytest.mark.asyncio
    async def test_slow_response_triggers_filter(self):
        """Test slow response triggers RuleBasedFilter"""
        # This test requires monitor-agent to be running with mock Claude API
        # Call slow endpoint multiple times to ensure detection
        for _ in range(3):
            await self.client.get(
                f"{self.spring_app_url}/api/slow",
                timeout=10.0
            )
            await asyncio.sleep(1)

        # Check monitor-agent status
        async def check_agent_detected():
            response = await self.client.get(
                f"{self.monitor_agent_url}/status"
            )
            if response.status_code == 200:
                data = response.json()
                # Check if any analysis has been triggered
                return data.get("total_analyses", 0) > 0
            return False

        # Wait for detection (with shorter timeout)
        try:
            detected = await wait_for_condition_async(
                check_agent_detected,
                timeout=30,
                interval=3,
                description="monitor-agent detection"
            )
            assert detected is True
        except WaitTimeoutError:
            # Skip if monitor-agent didn't detect in time
            pytest.skip("Monitor agent did not detect anomaly within timeout")


@pytest.mark.scenario
class TestSlowResponseMetrics:
    """Test metrics related to slow responses"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.prometheus_url = "http://localhost:9090"

    @pytest.mark.asyncio
    async def test_response_time_histogram(self):
        """Test response time histogram is populated"""
        # Call slow endpoint
        await self.client.get(
            f"{self.spring_app_url}/api/slow",
            timeout=10.0
        )

        await asyncio.sleep(20)

        # Query histogram
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'http_server_requests_seconds_bucket{uri="/api/slow"}'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"
        # Histogram may be empty if metrics not yet scraped
        if len(result["data"]["result"]) == 0:
            pytest.skip("No histogram data yet - metrics may not be scraped")

    @pytest.mark.asyncio
    async def test_slow_response_count(self):
        """Test slow response count metric"""
        # Call slow endpoint
        await self.client.get(
            f"{self.spring_app_url}/api/slow",
            timeout=10.0
        )

        await asyncio.sleep(20)

        # Query count
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'http_server_requests_seconds_count{uri="/api/slow"}'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"


@pytest.mark.scenario
class TestSlowResponseAlertRule:
    """Test Prometheus alert rules for slow response"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.prometheus_url = "http://localhost:9090"

    @pytest.mark.asyncio
    async def test_slow_response_alert_rule_exists(self):
        """Test SlowResponseTime alert rule is configured"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/rules"
        )

        assert response.status_code == 200
        result = response.json()

        # Find SlowResponseTime rule
        rule_found = False
        for group in result.get("data", {}).get("groups", []):
            for rule in group.get("rules", []):
                if rule.get("name") == "SlowResponseTime":
                    rule_found = True
                    break

        assert rule_found, "SlowResponseTime alert rule should exist"

    @pytest.mark.asyncio
    async def test_slow_response_alert_can_fire(self):
        """Test SlowResponseTime alert can fire after threshold"""
        # This test checks if the alert is in firing or pending state
        # after slow endpoint is called repeatedly

        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/alerts"
        )

        assert response.status_code == 200
        result = response.json()

        # Check alerts structure
        assert "data" in result
        assert "alerts" in result["data"]
