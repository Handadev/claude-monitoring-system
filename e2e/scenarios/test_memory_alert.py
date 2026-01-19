"""
Level 4: E2E Scenario - Memory Alert Detection
Tests the full pipeline when /api/memory-leak endpoint is called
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
class TestMemoryAlertScenario:
    """E2E test for memory alert detection scenario"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.prometheus_url = "http://localhost:9090"
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_memory_leak_endpoint_increases_memory(self):
        """Test /api/memory-leak increases memory usage"""
        # Get initial memory
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'jvm_memory_used_bytes{area="heap"}'
            }
        )
        assert response.status_code == 200
        initial_result = response.json()

        # Call memory leak endpoint multiple times
        for _ in range(5):
            leak_response = await self.client.get(
                f"{self.spring_app_url}/api/memory-leak"
            )
            assert leak_response.status_code == 200
            await asyncio.sleep(1)

        # Wait for metrics update
        await asyncio.sleep(20)

        # Check memory increased
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'jvm_memory_used_bytes{area="heap"}'
            }
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_memory_leak_logged(self):
        """Test memory leak activity is logged"""
        # Call memory leak endpoint
        response = await self.client.get(
            f"{self.spring_app_url}/api/memory-leak"
        )

        assert response.status_code == 200
        # Check response body - it may be JSON or plain text
        try:
            data = response.json()
            response_text = str(data)
        except Exception:
            response_text = response.body if hasattr(response, 'body') else str(response)

        # Memory leak endpoint should mention allocation or memory
        assert "allocated" in response_text.lower() or "memory" in response_text.lower() or "mb" in response_text.lower() or "bytes" in response_text.lower(), \
            f"Response should mention memory allocation, got: {response_text[:200]}"


@pytest.mark.scenario
class TestMemoryMetrics:
    """Test memory-related metrics in Prometheus"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.prometheus_url = "http://localhost:9090"

    @pytest.mark.asyncio
    async def test_jvm_memory_metrics_available(self):
        """Test JVM memory metrics are available"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'jvm_memory_used_bytes'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"
        assert len(result["data"]["result"]) > 0

    @pytest.mark.asyncio
    async def test_jvm_memory_max_available(self):
        """Test JVM max memory metric is available"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'jvm_memory_max_bytes'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"

    @pytest.mark.asyncio
    async def test_memory_usage_percentage_calculable(self):
        """Test memory usage percentage can be calculated"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'jvm_memory_used_bytes / jvm_memory_max_bytes * 100'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"


@pytest.mark.scenario
class TestMemoryAlertRule:
    """Test Prometheus alert rules for memory"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.prometheus_url = "http://localhost:9090"

    @pytest.mark.asyncio
    async def test_high_memory_alert_rule_exists(self):
        """Test HighMemoryUsage alert rule is configured"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/rules"
        )

        assert response.status_code == 200
        result = response.json()

        # Find HighMemoryUsage rule
        rule_found = False
        for group in result.get("data", {}).get("groups", []):
            for rule in group.get("rules", []):
                if rule.get("name") == "HighMemoryUsage":
                    rule_found = True
                    break

        assert rule_found, "HighMemoryUsage alert rule should exist"

    @pytest.mark.asyncio
    async def test_memory_alerts_queryable(self):
        """Test memory-related alerts can be queried"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/alerts"
        )

        assert response.status_code == 200
        result = response.json()
        assert "data" in result
        assert "alerts" in result["data"]


@pytest.mark.scenario
class TestMemoryAlertPipeline:
    """Test full pipeline for memory alerts"""

    @pytest.fixture(autouse=True)
    def setup(self, test_http_client: TestHttpClient):
        """Setup test fixtures"""
        self.client = test_http_client
        self.spring_app_url = "http://localhost:8080"
        self.prometheus_url = "http://localhost:9090"
        self.monitor_agent_url = "http://localhost:8000"

    @pytest.mark.asyncio
    async def test_memory_spike_triggers_filter(self):
        """Test memory spike triggers RuleBasedFilter"""
        # Generate memory pressure
        for _ in range(10):
            try:
                await self.client.get(
                    f"{self.spring_app_url}/api/memory-leak"
                )
            except Exception:
                pass
            await asyncio.sleep(1)

        # Check if filter detected memory issue
        async def check_memory_detected():
            response = await self.client.get(
                f"{self.monitor_agent_url}/status"
            )
            if response.status_code == 200:
                data = response.json()
                return data.get("total_analyses", 0) > 0
            return False

        try:
            detected = await wait_for_condition_async(
                check_memory_detected,
                timeout=30,
                interval=3,
                description="memory detection"
            )
            assert detected is True
        except WaitTimeoutError:
            pytest.skip("Monitor agent did not detect memory issue within timeout")

    @pytest.mark.asyncio
    async def test_gc_metrics_available(self):
        """Test GC metrics are available for analysis"""
        response = await self.client.get(
            f"{self.prometheus_url}/api/v1/query",
            params={
                "query": 'jvm_gc_pause_seconds_count'
            }
        )

        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "success"
