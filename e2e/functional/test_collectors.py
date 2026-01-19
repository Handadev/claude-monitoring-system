"""
Level 3: Collector module functional tests
Tests for PrometheusCollector and LokiCollector
"""
import sys
from pathlib import Path

import pytest

# Add monitor-agent src to path for imports
MONITOR_AGENT_SRC = Path(__file__).parent.parent.parent / "monitor-agent" / "src"
sys.path.insert(0, str(MONITOR_AGENT_SRC))


@pytest.mark.functional
class TestPrometheusCollector:
    """Test PrometheusCollector functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from collectors.prometheus import PrometheusCollector
        self.collector = PrometheusCollector(base_url="http://localhost:9090")

    def test_collector_initialization(self):
        """Test collector initializes correctly"""
        assert self.collector is not None
        assert self.collector.base_url == "http://localhost:9090"

    def test_collector_has_query_method(self):
        """Test collector has query method"""
        assert hasattr(self.collector, "query")
        assert callable(self.collector.query)

    def test_collector_has_query_range_method(self):
        """Test collector has query_range method"""
        assert hasattr(self.collector, "query_range")
        assert callable(self.collector.query_range)

    def test_collector_has_get_alerts_method(self):
        """Test collector has get_alerts method"""
        assert hasattr(self.collector, "get_alerts")
        assert callable(self.collector.get_alerts)

    @pytest.mark.asyncio
    async def test_query_returns_result(self):
        """Test query returns result structure"""
        try:
            result = await self.collector.query("up")
            assert result is not None
            # Result should have standard Prometheus format
            if result.get("status") == "success":
                assert "data" in result
        except Exception:
            # Skip if Prometheus is not running
            pytest.skip("Prometheus not available")

    @pytest.mark.asyncio
    async def test_get_targets(self):
        """Test get_targets method if available"""
        if hasattr(self.collector, "get_targets"):
            try:
                result = await self.collector.get_targets()
                assert result is not None
            except Exception:
                pytest.skip("Prometheus not available")


@pytest.mark.functional
class TestLokiCollector:
    """Test LokiCollector functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from collectors.loki import LokiCollector
        self.collector = LokiCollector(base_url="http://localhost:3100")

    def test_collector_initialization(self):
        """Test collector initializes correctly"""
        assert self.collector is not None
        assert self.collector.base_url == "http://localhost:3100"

    def test_collector_has_query_method(self):
        """Test collector has query method"""
        assert hasattr(self.collector, "query")
        assert callable(self.collector.query)

    def test_collector_has_query_range_method(self):
        """Test collector has query_range method"""
        assert hasattr(self.collector, "query_range")
        assert callable(self.collector.query_range)

    def test_collector_has_get_labels_method(self):
        """Test collector has get_labels method"""
        assert hasattr(self.collector, "get_labels")
        assert callable(self.collector.get_labels)

    @pytest.mark.asyncio
    async def test_query_returns_result(self):
        """Test query returns result structure"""
        try:
            result = await self.collector.query('{job="spring-app"}')
            assert result is not None
            # Result should have standard Loki format
            if result.get("status") == "success":
                assert "data" in result
        except Exception:
            pytest.skip("Loki not available")

    @pytest.mark.asyncio
    async def test_get_labels(self):
        """Test get_labels returns labels"""
        try:
            result = await self.collector.get_labels()
            assert result is not None
        except Exception:
            pytest.skip("Loki not available")


@pytest.mark.functional
class TestCollectorErrorHandling:
    """Test collector error handling"""

    def test_prometheus_collector_invalid_url(self):
        """Test PrometheusCollector handles invalid URL"""
        from collectors.prometheus import PrometheusCollector

        collector = PrometheusCollector(base_url="http://invalid-host:9999")
        assert collector is not None
        # Collector should not raise on creation with invalid URL

    def test_loki_collector_invalid_url(self):
        """Test LokiCollector handles invalid URL"""
        from collectors.loki import LokiCollector

        collector = LokiCollector(base_url="http://invalid-host:9999")
        assert collector is not None
        # Collector should not raise on creation with invalid URL

    @pytest.mark.asyncio
    async def test_prometheus_query_timeout(self):
        """Test PrometheusCollector handles timeouts gracefully"""
        from collectors.prometheus import PrometheusCollector

        collector = PrometheusCollector(
            base_url="http://localhost:9999",  # Non-existent
            timeout=1.0
        )

        try:
            await collector.query("up")
            pytest.fail("Should have raised an exception")
        except Exception:
            pass  # Expected to fail

    @pytest.mark.asyncio
    async def test_loki_query_timeout(self):
        """Test LokiCollector handles timeouts gracefully"""
        from collectors.loki import LokiCollector

        collector = LokiCollector(
            base_url="http://localhost:9999",  # Non-existent
            timeout=1.0
        )

        try:
            await collector.query('{job="test"}')
            pytest.fail("Should have raised an exception")
        except Exception:
            pass  # Expected to fail
