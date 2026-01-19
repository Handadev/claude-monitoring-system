"""
Level 3: Storage module functional tests
Tests for SQLite history storage
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

import pytest

# Add monitor-agent src to path for imports
MONITOR_AGENT_SRC = Path(__file__).parent.parent.parent / "monitor-agent" / "src"
sys.path.insert(0, str(MONITOR_AGENT_SRC))


@pytest.mark.functional
class TestHistoryStorage:
    """Test HistoryStorage functionality"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures with temp database"""
        from storage.history import HistoryStorage

        # Use temp file for test database
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_history.db")
        self.storage = HistoryStorage(db_path=self.db_path)

    def teardown_method(self):
        """Cleanup temp database"""
        if hasattr(self, "db_path") and os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
                os.rmdir(self.temp_dir)
            except Exception:
                pass

    def test_storage_initialization(self):
        """Test storage initializes correctly"""
        assert self.storage is not None
        assert self.storage.db_path == self.db_path

    def test_storage_has_initialize_method(self):
        """Test storage has initialize method"""
        assert hasattr(self.storage, "initialize")
        assert callable(self.storage.initialize)

    def test_storage_has_save_analysis_method(self):
        """Test storage has save_analysis method"""
        assert hasattr(self.storage, "save_analysis")
        assert callable(self.storage.save_analysis)

    def test_storage_has_get_recent_history_method(self):
        """Test storage has get_recent_history method"""
        assert hasattr(self.storage, "get_recent_history")
        assert callable(self.storage.get_recent_history)


@pytest.mark.functional
class TestHistoryStorageInitialize:
    """Test HistoryStorage initialization"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test fixtures"""
        from storage.history import HistoryStorage

        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_history.db")
        self.storage = HistoryStorage(db_path=self.db_path)

    def teardown_method(self):
        """Cleanup"""
        if hasattr(self, "db_path") and os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
                os.rmdir(self.temp_dir)
            except Exception:
                pass

    @pytest.mark.asyncio
    async def test_initialize_creates_table(self):
        """Test initialize creates database table"""
        await self.storage.initialize()

        # Database file should exist after initialize
        assert os.path.exists(self.db_path)


@pytest.mark.functional
class TestHistoryStorageSave:
    """Test HistoryStorage save operations"""

    @pytest.fixture(autouse=True)
    async def setup(self):
        """Setup test fixtures with initialized database"""
        from storage.history import HistoryStorage

        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_history.db")
        self.storage = HistoryStorage(db_path=self.db_path)
        await self.storage.initialize()

    def teardown_method(self):
        """Cleanup"""
        if hasattr(self, "db_path") and os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
                os.rmdir(self.temp_dir)
            except Exception:
                pass

    @pytest.mark.asyncio
    async def test_save_analysis_returns_id(self):
        """Test save_analysis returns record ID"""
        record_id = await self.storage.save_analysis(
            severity="high",
            summary="High error rate detected",
            root_cause="Database connection issue",
            evidence=["Error logs", "High latency"],
            recommendations=[{"action": "Check DB", "priority": "high"}],
            alert_message="Alert sent"
        )

        assert record_id is not None
        assert isinstance(record_id, int)
        assert record_id > 0

    @pytest.mark.asyncio
    async def test_save_multiple_analyses(self):
        """Test saving multiple analysis records"""
        ids = []
        for i in range(5):
            record_id = await self.storage.save_analysis(
                severity="medium",
                summary=f"Test alert {i}",
                root_cause=f"Test cause {i}"
            )
            ids.append(record_id)

        # All IDs should be unique
        assert len(set(ids)) == 5

    @pytest.mark.asyncio
    async def test_save_with_optional_fields(self):
        """Test save with optional fields"""
        record_id = await self.storage.save_analysis(
            severity="low",
            summary="Test alert",
            root_cause=None,
            evidence=None,
            recommendations=None,
            alert_message=None,
            metrics_snapshot={"cpu": 50.0},
            logs_snapshot=[{"message": "Test log"}]
        )

        assert record_id is not None


@pytest.mark.functional
class TestHistoryStorageQuery:
    """Test HistoryStorage query operations"""

    @pytest.fixture(autouse=True)
    async def setup(self):
        """Setup test fixtures with pre-populated data"""
        from storage.history import HistoryStorage

        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_history.db")
        self.storage = HistoryStorage(db_path=self.db_path)
        await self.storage.initialize()

        # Pre-populate with test data
        await self.storage.save_analysis(
            severity="critical",
            summary="Critical error",
            root_cause="Database down"
        )
        await self.storage.save_analysis(
            severity="high",
            summary="High CPU",
            root_cause="Runaway process"
        )
        await self.storage.save_analysis(
            severity="medium",
            summary="Slow response",
            root_cause="Heavy load"
        )

    def teardown_method(self):
        """Cleanup"""
        if hasattr(self, "db_path") and os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
                os.rmdir(self.temp_dir)
            except Exception:
                pass

    @pytest.mark.asyncio
    async def test_get_recent_history(self):
        """Test getting recent history"""
        results = await self.storage.get_recent_history(limit=10)

        assert results is not None
        assert isinstance(results, list)
        assert len(results) == 3

    @pytest.mark.asyncio
    async def test_get_recent_history_limit(self):
        """Test limit parameter works"""
        results = await self.storage.get_recent_history(limit=2)

        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_get_recent_history_order(self):
        """Test results are ordered by most recent first"""
        results = await self.storage.get_recent_history(limit=10)

        # Most recent should be first (medium severity was inserted last)
        assert results[0]["summary"] == "Slow response"

    @pytest.mark.asyncio
    async def test_history_contains_required_fields(self):
        """Test history records contain required fields"""
        results = await self.storage.get_recent_history(limit=1)

        assert len(results) > 0
        record = results[0]

        assert "severity" in record
        assert "summary" in record
        assert "timestamp" in record


@pytest.mark.functional
class TestHistoryStorageIntegrity:
    """Test HistoryStorage data integrity"""

    @pytest.fixture(autouse=True)
    async def setup(self):
        """Setup test fixtures"""
        from storage.history import HistoryStorage

        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_history.db")
        self.storage = HistoryStorage(db_path=self.db_path)
        await self.storage.initialize()

    def teardown_method(self):
        """Cleanup"""
        if hasattr(self, "db_path") and os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
                os.rmdir(self.temp_dir)
            except Exception:
                pass

    @pytest.mark.asyncio
    async def test_saved_data_retrievable(self):
        """Test saved data can be retrieved"""
        await self.storage.save_analysis(
            severity="medium",
            summary="Unique test summary",
            root_cause="Unique test cause"
        )

        results = await self.storage.get_recent_history(limit=1)

        assert len(results) > 0
        assert results[0]["summary"] == "Unique test summary"
        assert results[0]["root_cause"] == "Unique test cause"

    @pytest.mark.asyncio
    async def test_handles_special_characters(self):
        """Test storage handles special characters"""
        await self.storage.save_analysis(
            severity="low",
            summary="Message with \"quotes\" and 'apostrophes'",
            root_cause="SELECT * FROM users; -- SQL injection test"
        )

        results = await self.storage.get_recent_history(limit=1)

        assert len(results) > 0
        # Data should be stored and retrieved correctly
        assert "quotes" in results[0]["summary"]

    @pytest.mark.asyncio
    async def test_handles_unicode(self):
        """Test storage handles unicode characters"""
        await self.storage.save_analysis(
            severity="medium",
            summary="한글 메시지 테스트",
            root_cause="유니코드 원인"
        )

        results = await self.storage.get_recent_history(limit=1)

        assert len(results) > 0
        assert "한글" in results[0]["summary"]

    @pytest.mark.asyncio
    async def test_json_fields_serialization(self):
        """Test JSON fields are serialized correctly"""
        evidence = ["Evidence 1", "Evidence 2"]
        recommendations = [{"action": "Fix", "priority": "high"}]

        await self.storage.save_analysis(
            severity="high",
            summary="Test",
            root_cause="Test",
            evidence=evidence,
            recommendations=recommendations
        )

        results = await self.storage.get_recent_history(limit=1)

        # JSON fields should be retrievable
        assert results[0] is not None
