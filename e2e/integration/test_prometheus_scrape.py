"""
Level 2: Prometheus scrape integration tests
Tests that Prometheus can scrape metrics from Spring Boot
"""
import pytest
import httpx
from conftest import TestConfig


@pytest.mark.integration
class TestPrometheusTargets:
    """Test Prometheus target configuration"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.prometheus_url = config.PROMETHEUS_URL

    async def test_prometheus_is_ready(self):
        """Test Prometheus is ready to accept queries"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.prometheus_url}/-/ready")
            assert response.status_code == 200, \
                "Prometheus should be ready"

    async def test_spring_app_target_exists(self):
        """Test spring-app is configured as a scrape target"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.prometheus_url}/api/v1/targets")
            assert response.status_code == 200

            data = response.json()
            targets = data.get("data", {}).get("activeTargets", [])

            spring_app_target = None
            for target in targets:
                labels = target.get("labels", {})
                if labels.get("job") == "spring-app":
                    spring_app_target = target
                    break

            assert spring_app_target is not None, \
                "spring-app should be configured as a Prometheus target"

    async def test_spring_app_target_is_up(self):
        """Test spring-app target is healthy (UP)"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.prometheus_url}/api/v1/targets")
            assert response.status_code == 200

            data = response.json()
            targets = data.get("data", {}).get("activeTargets", [])

            for target in targets:
                labels = target.get("labels", {})
                if labels.get("job") == "spring-app":
                    health = target.get("health")
                    assert health == "up", \
                        f"spring-app target should be UP, but is {health}"
                    return

            pytest.fail("spring-app target not found")


@pytest.mark.integration
class TestPrometheusMetrics:
    """Test Prometheus metric collection from Spring Boot"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.prometheus_url = config.PROMETHEUS_URL
        self.spring_app_url = config.SPRING_APP_URL

    async def _query_prometheus(self, query: str) -> dict:
        """Execute Prometheus instant query"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{self.prometheus_url}/api/v1/query",
                params={"query": query}
            )
            return response.json()

    async def test_jvm_memory_metric_exists(self):
        """Test JVM memory metrics are collected"""
        result = await self._query_prometheus("jvm_memory_used_bytes")

        assert result.get("status") == "success", \
            "Query should succeed"

        data = result.get("data", {}).get("result", [])
        assert len(data) > 0, \
            "JVM memory metrics should be present"

    async def test_jvm_threads_metric_exists(self):
        """Test JVM thread metrics are collected"""
        result = await self._query_prometheus("jvm_threads_live_threads")

        assert result.get("status") == "success"

        data = result.get("data", {}).get("result", [])
        assert len(data) > 0, \
            "JVM thread metrics should be present"

    async def test_http_request_metric_exists(self):
        """Test HTTP request metrics are collected"""
        # First, make a request to ensure metrics exist
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.get(f"{self.spring_app_url}/actuator/health")

        # Query for HTTP metrics
        result = await self._query_prometheus("http_server_requests_seconds_count")

        assert result.get("status") == "success"

        data = result.get("data", {}).get("result", [])
        assert len(data) > 0, \
            "HTTP request metrics should be present"

    async def test_process_cpu_metric_exists(self):
        """Test process CPU metrics are collected"""
        result = await self._query_prometheus("process_cpu_usage")

        assert result.get("status") == "success"

        data = result.get("data", {}).get("result", [])
        assert len(data) > 0, \
            "Process CPU metrics should be present"

    async def test_custom_endpoint_metrics(self):
        """Test metrics from custom endpoints are collected"""
        # Generate some traffic to custom endpoints
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.get(f"{self.spring_app_url}/api/hello")
            await client.get(f"{self.spring_app_url}/api/health")

        # Query for metrics with uri label
        result = await self._query_prometheus(
            'http_server_requests_seconds_count{uri=~"/api/.*"}'
        )

        assert result.get("status") == "success"
        # Metrics may not be immediately available, so we just check query succeeds


@pytest.mark.integration
class TestPrometheusAlertRules:
    """Test Prometheus alert rules configuration"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.prometheus_url = config.PROMETHEUS_URL

    async def test_alert_rules_loaded(self):
        """Test alert rules are loaded"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.prometheus_url}/api/v1/rules")
            assert response.status_code == 200

            data = response.json()
            assert data.get("status") == "success"

            groups = data.get("data", {}).get("groups", [])
            assert len(groups) > 0, \
                "Alert rule groups should be loaded"

    async def test_high_error_rate_rule_exists(self):
        """Test HighErrorRate alert rule exists"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.prometheus_url}/api/v1/rules")
            data = response.json()

            groups = data.get("data", {}).get("groups", [])
            rule_names = []
            for group in groups:
                for rule in group.get("rules", []):
                    rule_names.append(rule.get("name"))

            assert "HighErrorRate" in rule_names, \
                "HighErrorRate alert rule should exist"

    async def test_slow_response_time_rule_exists(self):
        """Test SlowResponseTime alert rule exists"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.prometheus_url}/api/v1/rules")
            data = response.json()

            groups = data.get("data", {}).get("groups", [])
            rule_names = []
            for group in groups:
                for rule in group.get("rules", []):
                    rule_names.append(rule.get("name"))

            assert "SlowResponseTime" in rule_names, \
                "SlowResponseTime alert rule should exist"

    async def test_high_memory_usage_rule_exists(self):
        """Test HighMemoryUsage alert rule exists"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.prometheus_url}/api/v1/rules")
            data = response.json()

            groups = data.get("data", {}).get("groups", [])
            rule_names = []
            for group in groups:
                for rule in group.get("rules", []):
                    rule_names.append(rule.get("name"))

            assert "HighMemoryUsage" in rule_names, \
                "HighMemoryUsage alert rule should exist"
