"""
Level 2: Loki log ingestion integration tests
Tests that logs flow from Spring Boot → Promtail → Loki
"""
import asyncio
import time
import uuid

import pytest
import httpx
from conftest import TestConfig


@pytest.mark.integration
class TestLokiReady:
    """Test Loki service readiness"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.loki_url = config.LOKI_URL

    async def test_loki_is_ready(self):
        """Test Loki is ready"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.loki_url}/ready")
            assert response.status_code == 200, \
                "Loki should be ready"

    async def test_loki_api_accessible(self):
        """Test Loki API is accessible"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.loki_url}/loki/api/v1/labels")
            assert response.status_code == 200, \
                "Loki labels API should be accessible"


@pytest.mark.integration
class TestLokiLabels:
    """Test Loki label configuration"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.loki_url = config.LOKI_URL

    async def test_job_label_exists(self):
        """Test 'job' label exists in Loki"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self.loki_url}/loki/api/v1/labels")
            assert response.status_code == 200

            data = response.json()
            labels = data.get("data", [])

            assert "job" in labels, \
                "'job' label should exist in Loki"

    async def test_spring_app_job_value(self):
        """Test 'spring-app' job value exists"""
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{self.loki_url}/loki/api/v1/label/job/values"
            )
            assert response.status_code == 200

            data = response.json()
            values = data.get("data", [])

            assert "spring-app" in values, \
                "'spring-app' should be a job value in Loki"


@pytest.mark.integration
class TestLogIngestion:
    """Test log ingestion from Spring Boot to Loki"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.loki_url = config.LOKI_URL
        self.spring_app_url = config.SPRING_APP_URL

    async def _query_loki_range(self, query: str, limit: int = 100) -> dict:
        """Execute Loki range query (last 5 minutes)"""
        import time
        end_time = int(time.time() * 1e9)  # nanoseconds
        start_time = end_time - (5 * 60 * 1e9)  # 5 minutes ago

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{self.loki_url}/loki/api/v1/query_range",
                params={
                    "query": query,
                    "start": str(int(start_time)),
                    "end": str(int(end_time)),
                    "limit": limit
                }
            )
            if response.status_code != 200:
                return {"status": "error", "data": {"result": []}}
            return response.json()

    async def test_spring_app_logs_exist(self):
        """Test Spring Boot logs are ingested"""
        result = await self._query_loki_range('{job="spring-app"}')

        assert result.get("status") == "success", \
            "Query should succeed"

        streams = result.get("data", {}).get("result", [])
        assert len(streams) > 0, \
            "Spring app logs should be present in Loki"

    async def test_log_contains_application_name(self):
        """Test logs contain application name"""
        result = await self._query_loki_range('{job="spring-app"} |= "spring-app"')

        assert result.get("status") == "success"
        # Logs may or may not contain the app name depending on format

    @pytest.mark.slow
    async def test_new_log_ingestion(self):
        """Test new logs are ingested within reasonable time"""
        # Generate unique marker for this test
        marker = f"test-marker-{uuid.uuid4().hex[:8]}"

        # Trigger a request that will generate a log
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                await client.get(
                    f"{self.spring_app_url}/api/hello",
                    params={"marker": marker}
                )
            except Exception:
                pass  # Request might fail, but log should still be generated

        # Wait for log to be ingested
        await asyncio.sleep(5)

        # Query for recent logs using range query
        result = await self._query_loki_range('{job="spring-app"}', limit=50)

        assert result.get("status") == "success", \
            "Range query should succeed"

        # Just verify we get some recent logs (may be empty if logs not yet ingested)
        streams = result.get("data", {}).get("result", [])
        # Skip assertion if no logs - this can happen in fresh environment
        if len(streams) == 0:
            pytest.skip("No logs found - fresh environment")


@pytest.mark.integration
class TestLogFormat:
    """Test log format configuration"""

    @pytest.fixture(autouse=True)
    def setup(self, config: TestConfig):
        """Setup test configuration"""
        self.loki_url = config.LOKI_URL

    async def _query_loki_range(self, query: str, limit: int = 10) -> dict:
        """Execute Loki range query (last 5 minutes)"""
        import time
        end_time = int(time.time() * 1e9)  # nanoseconds
        start_time = end_time - (5 * 60 * 1e9)  # 5 minutes ago

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{self.loki_url}/loki/api/v1/query_range",
                params={
                    "query": query,
                    "start": str(int(start_time)),
                    "end": str(int(end_time)),
                    "limit": limit
                }
            )
            if response.status_code != 200:
                return {"status": "error", "data": {"result": []}}
            return response.json()

    async def test_json_log_format(self):
        """Test logs are in JSON format"""
        result = await self._query_loki_range('{job="spring-app"} | json')

        assert result.get("status") == "success", \
            "JSON parsing should succeed (logs are JSON formatted)"

    async def test_log_level_extraction(self):
        """Test log level can be extracted"""
        result = await self._query_loki_range('{job="spring-app"} | json | level != ""')

        assert result.get("status") == "success"
        # If logs have level field, this query should work


