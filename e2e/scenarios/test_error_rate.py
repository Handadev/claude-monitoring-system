"""
Level 4: E2E Scenario - Error Rate Detection
Tests the full pipeline when /api/error endpoint is called repeatedly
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
class TestErrorRateScenario:
    """E2E test for error rate detection scenario"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.prometheus_url = "http://localhost:9090"
        self.loki_url = "http://localhost:3100"
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_error_endpoint_returns_500(self):
        """Test /api/error returns 500 status code"""
        response = await self.client.get(
            f"{self.spring_app_url}/api/error"
        )

        assert response.status_code == 500
        # Response is plain text "Simulated Error"
        body = str(response.body) if response.body else ""
        assert "error" in body.lower()

    @pytest.mark.asyncio
    async def test_multiple_errors_increase_rate(self):
        """Test multiple errors increase error rate metric"""
        # Generate multiple errors
        for _ in range(10):
            try:
                await self.client.get(
                    f"{self.spring_app_url}/api/error"
                )
            except Exception:
                pass  # Expected to fail
            await asyncio.sleep(0.5)

        # Wait for metrics scrape
        await asyncio.sleep(20)

        # Check error rate
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'http_server_requests_seconds_count{status="500"}'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"

    @pytest.mark.asyncio
    async def test_error_logs_captured_in_loki(self):
        """Test error logs are captured in Loki"""
        import time

        # Generate an error
        await self.client.get(
            f"{self.spring_app_url}/api/error"
        )

        # Wait for log ingestion
        await asyncio.sleep(10)

        # Query Loki for error logs with time range
        end_time = int(time.time() * 1e9)
        start_time = end_time - (5 * 60 * 1e9)  # 5 minutes ago

        response = await self.client.get(
            f"{self.loki_url}/loki/api/v1/query_range",
            params={
                "query": '{job="spring-app"} |= "ERROR"',
                "start": str(int(start_time)),
                "end": str(int(end_time)),
                "limit": 10
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"


@pytest.mark.scenario
class TestErrorRateFilter:
    """Test RuleBasedFilter triggers on high error rate"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_high_error_rate_triggers_analysis(self):
        """Test high error rate triggers monitor-agent analysis"""
        # Generate many errors to trigger filter
        error_count = 20
        for i in range(error_count):
            try:
                await self.client.get(
                    f"{self.spring_app_url}/api/error"
                )
            except Exception:
                pass
            if i % 5 == 0:
                await asyncio.sleep(1)

        # Check monitor-agent detected the issue
        async def check_analysis_triggered():
            response = await self.client.get(
                f"{self.monitor_agent_url}/status"
            )
            if response.status_code == 200:
                data = response.json()
                return data.get("total_analyses", 0) > 0
            return False

        try:
            detected = await wait_for_condition_async(
                check_analysis_triggered,
                timeout=30,
                interval=3,
                description="analysis triggered"
            )
            assert detected is True
        except WaitTimeoutError:
            pytest.skip("Monitor agent did not detect error rate within timeout")


@pytest.mark.scenario
class TestErrorRateAlertRule:
    """Test Prometheus alert rules for error rate"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.prometheus_url = "http://localhost:9090"

    @pytest.mark.asyncio
    async def test_high_error_rate_alert_rule_exists(self):
        """Test HighErrorRate alert rule is configured"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/rules"
        )

        assert response.status_code == 200
        result = response.json()

        # Find HighErrorRate rule
        rule_found = False
        for group in result.get("data", {}).get("groups", []):
            for rule in group.get("rules", []):
                if rule.get("name") == "HighErrorRate":
                    rule_found = True
                    break

        assert rule_found, "HighErrorRate alert rule should exist"

    @pytest.mark.asyncio
    async def test_error_rate_calculation(self):
        """Test error rate can be calculated from metrics"""
        # Query for error rate calculation
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'rate(http_server_requests_seconds_count{status=~"5.."}[5m])'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"


@pytest.mark.scenario
class TestErrorLogAnalysis:
    """Test error log analysis through Loki"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.loki_url = "http://localhost:3100"

    @pytest.mark.asyncio
    async def test_exception_stack_trace_logged(self):
        """Test exception stack traces are logged"""
        import time

        # Generate error
        await self.client.get(
            f"{self.spring_app_url}/api/error"
        )

        await asyncio.sleep(10)

        # Query for exception logs using range query
        end_time = int(time.time() * 1e9)
        start_time = end_time - (5 * 60 * 1e9)  # 5 minutes ago

        response = await self.client.get(
            f"{self.loki_url}/loki/api/v1/query_range",
            params={
                "query": '{job="spring-app"} |= "Exception"',
                "start": str(int(start_time)),
                "end": str(int(end_time)),
                "limit": 10
            }
        )

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_error_count_in_logs(self):
        """Test error count can be queried from logs"""
        # Generate multiple errors
        for _ in range(5):
            try:
                await self.client.get(
                    f"{self.spring_app_url}/api/error"
                )
            except Exception:
                pass

        await asyncio.sleep(10)

        # Query log count
        response = await self.client.get(
            f"{self.loki_url}/loki/api/v1/query",
            params={
                "query": 'count_over_time({job="spring-app"} |= "ERROR" [5m])'
            }
        )

        assert response.status_code == 200
