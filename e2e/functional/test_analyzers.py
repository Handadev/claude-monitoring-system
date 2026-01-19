"""
Level 3: Analyzer module functional tests
Tests for ClaudeAnalyzer with Mock
"""
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Add monitor-agent src to path for imports
MONITOR_AGENT_SRC = Path(__file__).parent.parent.parent / "monitor-agent" / "src"
sys.path.insert(0, str(MONITOR_AGENT_SRC))


@pytest.mark.functional
class TestClaudeAnalyzer:
    """Test ClaudeAnalyzer functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from analyzers.claude import ClaudeAnalyzer
        self.analyzer_class = ClaudeAnalyzer

    def test_analyzer_class_exists(self):
        """Test analyzer class exists"""
        assert self.analyzer_class is not None

    def test_analyzer_initialization(self):
        """Test analyzer initializes correctly"""
        analyzer = self.analyzer_class(api_key="test-key")
        assert analyzer is not None
        assert analyzer.client is not None

    def test_analyzer_has_classify_method(self):
        """Test analyzer has classify method"""
        analyzer = self.analyzer_class(api_key="test-key")
        assert hasattr(analyzer, "classify")
        assert callable(analyzer.classify)

    def test_analyzer_has_analyze_method(self):
        """Test analyzer has analyze method"""
        analyzer = self.analyzer_class(api_key="test-key")
        assert hasattr(analyzer, "analyze")
        assert callable(analyzer.analyze)

    def test_analyzer_models_configured(self):
        """Test analyzer has model configuration"""
        analyzer = self.analyzer_class(api_key="test-key")
        assert hasattr(analyzer, "classification_model")
        assert hasattr(analyzer, "analysis_model")
        assert "haiku" in analyzer.classification_model.lower()


@pytest.mark.functional
class TestClaudeAnalyzerWithMock:
    """Test ClaudeAnalyzer with mocked Claude API"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from analyzers.claude import ClaudeAnalyzer
        self.analyzer = ClaudeAnalyzer(api_key="test-key")

    @pytest.mark.asyncio
    async def test_classify_returns_classification_result(self):
        """Test classify returns ClassificationResult"""
        from analyzers.claude import ClassificationResult

        mock_response = MagicMock()
        mock_response.content = [MagicMock()]
        mock_response.content[0].text = '''{
            "is_anomaly": true,
            "severity": "high",
            "confidence": 0.9,
            "reason": "High CPU usage detected",
            "key_indicators": ["cpu > 90%"]
        }'''

        with patch.object(self.analyzer.client.messages, "create", new_callable=AsyncMock) as mock_create:
            mock_create.return_value = mock_response

            metrics_summary = {"cpu_usage": 95.0, "memory_usage": 70.0}
            triggered_rules = ["high_cpu: 95% > 80%"]
            error_logs = []

            result = await self.analyzer.classify(
                metrics_summary=metrics_summary,
                triggered_rules=triggered_rules,
                error_logs=error_logs
            )

            assert isinstance(result, ClassificationResult)
            assert result.is_anomaly is True
            assert result.severity == "high"

    @pytest.mark.asyncio
    async def test_analyze_returns_analysis_result(self):
        """Test analyze returns AnalysisResult"""
        from analyzers.claude import AnalysisResult, ClassificationResult

        mock_response = MagicMock()
        mock_response.content = [MagicMock()]
        mock_response.content[0].text = '''{
            "summary": "High CPU usage causing performance degradation",
            "root_cause": "Inefficient query in background job",
            "evidence": ["CPU at 95%", "Slow response times"],
            "impact": {"current": "Performance degradation", "potential": "Service unavailability"},
            "recommendations": [{"action": "Optimize query", "priority": "high", "reason": "Main cause"}],
            "related_history": null,
            "alert_message": "High CPU alert",
            "follow_up": "Monitor after fix"
        }'''

        with patch.object(self.analyzer.client.messages, "create", new_callable=AsyncMock) as mock_create:
            mock_create.return_value = mock_response

            classification = ClassificationResult(
                is_anomaly=True,
                severity="high",
                confidence=0.9,
                reason="High CPU",
                key_indicators=["cpu > 90%"],
                raw_response=""
            )

            metrics = {"cpu_usage": 95.0}
            logs = [{"message": "Slow query detected"}]
            history = []

            result = await self.analyzer.analyze(
                classification=classification,
                metrics=metrics,
                logs=logs,
                history=history
            )

            assert isinstance(result, AnalysisResult)
            assert result.summary is not None
            assert result.root_cause is not None


@pytest.mark.functional
class TestClaudeAnalyzerPrompts:
    """Test ClaudeAnalyzer prompt handling"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from analyzers.claude import ClaudeAnalyzer
        # Use test prompts directory
        prompts_dir = Path(__file__).parent.parent.parent / "monitor-agent" / "prompts"
        self.analyzer = ClaudeAnalyzer(api_key="test-key", prompts_dir=str(prompts_dir))

    def test_analyzer_loads_classify_prompt(self):
        """Test analyzer loads classify prompt"""
        try:
            prompt = self.analyzer.classify_prompt
            assert prompt is not None
            assert "system" in prompt
            assert "user_template" in prompt
        except FileNotFoundError:
            pytest.skip("Prompt files not available in test environment")

    def test_analyzer_loads_analyze_prompt(self):
        """Test analyzer loads analyze prompt"""
        try:
            prompt = self.analyzer.analyze_prompt
            assert prompt is not None
            assert "system" in prompt
            assert "user_template" in prompt
        except FileNotFoundError:
            pytest.skip("Prompt files not available in test environment")


@pytest.mark.functional
class TestClaudeAnalyzerErrorHandling:
    """Test ClaudeAnalyzer error handling"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from analyzers.claude import ClaudeAnalyzer
        self.analyzer = ClaudeAnalyzer(api_key="test-key")

    @pytest.mark.asyncio
    async def test_handles_api_error(self):
        """Test analyzer handles API errors gracefully"""
        from anthropic import APIStatusError
        import httpx

        with patch.object(self.analyzer.client.messages, "create", new_callable=AsyncMock) as mock_create:
            mock_response = httpx.Response(500, request=httpx.Request("POST", "https://api.anthropic.com"))
            mock_create.side_effect = APIStatusError(
                message="Internal Server Error",
                response=mock_response,
                body=None
            )

            metrics_summary = {"cpu_usage": 95.0}
            triggered_rules = ["high_cpu"]
            error_logs = []

            with pytest.raises(APIStatusError):
                await self.analyzer.classify(metrics_summary, triggered_rules, error_logs)

    @pytest.mark.asyncio
    async def test_handles_invalid_json_response(self):
        """Test analyzer handles invalid JSON response"""
        from analyzers.claude import ClassificationResult

        mock_response = MagicMock()
        mock_response.content = [MagicMock()]
        mock_response.content[0].text = "This is not valid JSON"

        with patch.object(self.analyzer.client.messages, "create", new_callable=AsyncMock) as mock_create:
            mock_create.return_value = mock_response

            metrics_summary = {"cpu_usage": 95.0}
            triggered_rules = ["high_cpu"]
            error_logs = []

            # Should return fallback result instead of raising
            result = await self.analyzer.classify(metrics_summary, triggered_rules, error_logs)

            assert isinstance(result, ClassificationResult)
            # Fallback result should indicate parsing failure
            assert result.severity == "medium"


@pytest.mark.functional
class TestClassificationResult:
    """Test ClassificationResult helper methods"""

    def test_should_escalate_medium(self):
        """Test medium severity should escalate"""
        from analyzers.claude import ClassificationResult

        result = ClassificationResult(
            is_anomaly=True,
            severity="medium",
            confidence=0.8,
            reason="Test",
            key_indicators=[],
            raw_response=""
        )

        assert result.should_escalate() is True

    def test_should_escalate_low(self):
        """Test low severity should not escalate"""
        from analyzers.claude import ClassificationResult

        result = ClassificationResult(
            is_anomaly=True,
            severity="low",
            confidence=0.8,
            reason="Test",
            key_indicators=[],
            raw_response=""
        )

        assert result.should_escalate() is False

    def test_to_dict(self):
        """Test to_dict method"""
        from analyzers.claude import ClassificationResult

        result = ClassificationResult(
            is_anomaly=True,
            severity="high",
            confidence=0.9,
            reason="Test reason",
            key_indicators=["indicator1"],
            raw_response=""
        )

        result_dict = result.to_dict()

        assert isinstance(result_dict, dict)
        assert result_dict["is_anomaly"] is True
        assert result_dict["severity"] == "high"
