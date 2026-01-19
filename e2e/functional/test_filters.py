"""
Level 3: Filter module functional tests
Tests for RuleBasedFilter threshold validation
"""
import sys
from pathlib import Path

import pytest

# Add monitor-agent src to path for imports
MONITOR_AGENT_SRC = Path(__file__).parent.parent.parent / "monitor-agent" / "src"
sys.path.insert(0, str(MONITOR_AGENT_SRC))


@pytest.mark.functional
class TestRuleBasedFilter:
    """Test RuleBasedFilter functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from filters.rules import RuleBasedFilter
        self.filter = RuleBasedFilter()

    def test_filter_initialization(self):
        """Test filter initializes correctly"""
        assert self.filter is not None
        assert self.filter.config is not None

    def test_filter_has_filter_method(self):
        """Test filter has filter method"""
        assert hasattr(self.filter, "filter")
        assert callable(self.filter.filter)

    def test_filter_has_update_config_method(self):
        """Test filter has update_config method"""
        assert hasattr(self.filter, "update_config")
        assert callable(self.filter.update_config)

    def test_filter_returns_filter_result(self):
        """Test filter returns FilterResult"""
        from filters.rules import FilterResult

        metrics = {"cpu_usage": 50.0, "memory_usage": 60.0}
        logs = []

        result = self.filter.filter(metrics, logs)

        assert isinstance(result, FilterResult)
        assert hasattr(result, "is_anomaly")
        assert hasattr(result, "triggered_rules")
        assert hasattr(result, "metrics_summary")
        assert hasattr(result, "error_logs")


@pytest.mark.functional
class TestFilterThresholds:
    """Test filter threshold logic"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from filters.rules import RuleBasedFilter
        self.filter = RuleBasedFilter()

    def test_high_cpu_triggers_rule(self):
        """Test high CPU usage triggers rule"""
        metrics = {"cpu_usage": 95.0}  # > 80% threshold
        logs = []

        result = self.filter.filter(metrics, logs)

        assert result.is_anomaly is True
        assert any("cpu" in rule.lower() for rule in result.triggered_rules)

    def test_normal_cpu_no_trigger(self):
        """Test normal CPU usage doesn't trigger"""
        metrics = {"cpu_usage": 50.0}  # < 80% threshold
        logs = []

        result = self.filter.filter(metrics, logs)

        assert not any("cpu" in rule.lower() for rule in result.triggered_rules)

    def test_high_memory_triggers_rule(self):
        """Test high memory usage triggers rule"""
        metrics = {"memory_usage": 95.0}  # > 90% threshold
        logs = []

        result = self.filter.filter(metrics, logs)

        assert result.is_anomaly is True
        assert any("memory" in rule.lower() for rule in result.triggered_rules)

    def test_high_error_rate_triggers_rule(self):
        """Test high error rate triggers rule"""
        metrics = {"error_rate": 10.0}  # > 5% threshold
        logs = []

        result = self.filter.filter(metrics, logs)

        assert result.is_anomaly is True
        assert any("error" in rule.lower() for rule in result.triggered_rules)

    def test_slow_response_triggers_rule(self):
        """Test slow response time triggers rule"""
        metrics = {"response_time_ms": 5000}  # > 2000ms threshold
        logs = []

        result = self.filter.filter(metrics, logs)

        assert result.is_anomaly is True
        assert any("response" in rule.lower() or "slow" in rule.lower()
                   for rule in result.triggered_rules)


@pytest.mark.functional
class TestFilterLogs:
    """Test filter log processing"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from filters.rules import RuleBasedFilter
        self.filter = RuleBasedFilter()

    def test_error_log_triggers_rule(self):
        """Test error logs trigger rule"""
        metrics = {}
        logs = [
            {"message": "ERROR: Database connection failed"},
            {"message": "INFO: Normal operation"}
        ]

        result = self.filter.filter(metrics, logs)

        assert result.is_anomaly is True
        assert len(result.error_logs) > 0

    def test_exception_log_triggers_rule(self):
        """Test exception logs trigger rule"""
        metrics = {}
        logs = [
            {"message": "java.lang.NullPointerException at line 42"}
        ]

        result = self.filter.filter(metrics, logs)

        assert result.is_anomaly is True
        assert len(result.error_logs) > 0

    def test_normal_logs_no_trigger(self):
        """Test normal logs don't trigger"""
        metrics = {}
        logs = [
            {"message": "INFO: Application started"},
            {"message": "DEBUG: Processing request"}
        ]

        result = self.filter.filter(metrics, logs)

        assert len(result.error_logs) == 0

    def test_loki_format_logs(self):
        """Test Loki format logs are processed"""
        metrics = {}
        logs = [
            {"values": [["1234567890", "ERROR: Something failed"]]}
        ]

        result = self.filter.filter(metrics, logs)

        assert result.is_anomaly is True


@pytest.mark.functional
class TestFilterConfiguration:
    """Test filter configuration"""

    def test_filter_with_custom_config(self):
        """Test filter with custom configuration"""
        from filters.rules import RuleBasedFilter

        config = {
            "cpu_threshold": 90.0,
            "memory_threshold": 95.0,
            "error_rate_threshold": 10.0,
            "response_time_threshold_ms": 3000.0
        }

        filter_instance = RuleBasedFilter(config=config)

        assert filter_instance.config.cpu_threshold == 90.0
        assert filter_instance.config.memory_threshold == 95.0

    def test_update_config(self):
        """Test config update"""
        from filters.rules import RuleBasedFilter

        filter_instance = RuleBasedFilter()
        original_threshold = filter_instance.config.cpu_threshold

        filter_instance.update_config({"cpu_threshold": 95.0})

        assert filter_instance.config.cpu_threshold == 95.0
        assert filter_instance.config.cpu_threshold != original_threshold

    def test_filter_empty_inputs(self):
        """Test filter handles empty inputs"""
        from filters.rules import RuleBasedFilter

        filter_instance = RuleBasedFilter()

        result = filter_instance.filter({}, [])

        assert result.is_anomaly is False
        assert len(result.triggered_rules) == 0

    def test_filter_result_to_dict(self):
        """Test FilterResult to_dict method"""
        from filters.rules import RuleBasedFilter

        filter_instance = RuleBasedFilter()
        result = filter_instance.filter({"cpu_usage": 95.0}, [])

        result_dict = result.to_dict()

        assert isinstance(result_dict, dict)
        assert "is_anomaly" in result_dict
        assert "triggered_rules" in result_dict
