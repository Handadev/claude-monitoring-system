"""
Level 1: Container health check tests
Tests that all 7 containers are running and healthy
"""
import pytest
from conftest import TestConfig


@pytest.mark.infrastructure
class TestContainerHealth:
    """Test container health for all services"""

    @pytest.fixture(autouse=True)
    def setup(self, docker_client):
        """Setup docker client"""
        self.docker = docker_client
        self.project_name = "claude-monitor"

    def _get_container(self, service_name: str):
        """Get container by service name"""
        container_name = f"{self.project_name}-{service_name}-1"
        try:
            return self.docker.containers.get(container_name)
        except Exception:
            return None

    def _is_container_running(self, service_name: str) -> bool:
        """Check if container is running"""
        container = self._get_container(service_name)
        return container is not None and container.status == "running"

    def _is_container_healthy(self, service_name: str) -> bool:
        """Check if container is healthy (if healthcheck defined)"""
        container = self._get_container(service_name)
        if container is None:
            return False
        if container.status != "running":
            return False

        # Check health status if available
        state = container.attrs.get("State", {})
        if "Health" in state:
            return state["Health"].get("Status") == "healthy"

        # If no healthcheck, running is considered healthy
        return True

    # ============================================================
    # Individual Service Tests
    # ============================================================

    def test_spring_app_running(self):
        """Test spring-app container is running"""
        assert self._is_container_running("spring-app"), \
            "spring-app container should be running"

    def test_spring_app_healthy(self):
        """Test spring-app container is healthy"""
        assert self._is_container_healthy("spring-app"), \
            "spring-app container should be healthy"

    def test_prometheus_running(self):
        """Test prometheus container is running"""
        assert self._is_container_running("prometheus"), \
            "prometheus container should be running"

    def test_prometheus_healthy(self):
        """Test prometheus container is healthy"""
        assert self._is_container_healthy("prometheus"), \
            "prometheus container should be healthy"

    def test_alertmanager_running(self):
        """Test alertmanager container is running"""
        assert self._is_container_running("alertmanager"), \
            "alertmanager container should be running"

    def test_alertmanager_healthy(self):
        """Test alertmanager container is healthy"""
        assert self._is_container_healthy("alertmanager"), \
            "alertmanager container should be healthy"

    def test_loki_running(self):
        """Test loki container is running"""
        assert self._is_container_running("loki"), \
            "loki container should be running"

    def test_loki_healthy(self):
        """Test loki container is healthy"""
        assert self._is_container_healthy("loki"), \
            "loki container should be healthy"

    def test_promtail_running(self):
        """Test promtail container is running"""
        assert self._is_container_running("promtail"), \
            "promtail container should be running"

    def test_promtail_healthy(self):
        """Test promtail container is healthy"""
        assert self._is_container_healthy("promtail"), \
            "promtail container should be healthy"

    def test_grafana_running(self):
        """Test grafana container is running"""
        assert self._is_container_running("grafana"), \
            "grafana container should be running"

    def test_grafana_healthy(self):
        """Test grafana container is healthy"""
        assert self._is_container_healthy("grafana"), \
            "grafana container should be healthy"

    def test_monitor_agent_running(self):
        """Test monitor-agent container is running"""
        assert self._is_container_running("monitor-agent"), \
            "monitor-agent container should be running"

    def test_monitor_agent_healthy(self):
        """Test monitor-agent container is healthy"""
        assert self._is_container_healthy("monitor-agent"), \
            "monitor-agent container should be healthy"

    # ============================================================
    # Aggregate Tests
    # ============================================================

    def test_all_containers_running(self):
        """Test all 7 containers are running"""
        services = [
            "spring-app",
            "prometheus",
            "alertmanager",
            "loki",
            "promtail",
            "grafana",
            "monitor-agent"
        ]

        not_running = []
        for service in services:
            if not self._is_container_running(service):
                not_running.append(service)

        assert len(not_running) == 0, \
            f"Following containers are not running: {not_running}"

    def test_all_containers_healthy(self):
        """Test all 7 containers are healthy"""
        services = [
            "spring-app",
            "prometheus",
            "alertmanager",
            "loki",
            "promtail",
            "grafana",
            "monitor-agent"
        ]

        not_healthy = []
        for service in services:
            if not self._is_container_healthy(service):
                not_healthy.append(service)

        assert len(not_healthy) == 0, \
            f"Following containers are not healthy: {not_healthy}"


@pytest.mark.infrastructure
class TestContainerLogs:
    """Test container logs for errors"""

    @pytest.fixture(autouse=True)
    def setup(self, docker_client):
        """Setup docker client"""
        self.docker = docker_client
        self.project_name = "claude-monitor"

    def _get_container_logs(self, service_name: str, tail: int = 50) -> str:
        """Get recent container logs"""
        container_name = f"{self.project_name}-{service_name}-1"
        try:
            container = self.docker.containers.get(container_name)
            return container.logs(tail=tail).decode("utf-8")
        except Exception as e:
            return f"Error getting logs: {e}"

    def test_spring_app_no_fatal_errors(self):
        """Test spring-app has no fatal errors in logs"""
        logs = self._get_container_logs("spring-app")
        assert "FATAL" not in logs, \
            f"spring-app has FATAL errors in logs"

    def test_prometheus_no_fatal_errors(self):
        """Test prometheus has no fatal errors in logs"""
        logs = self._get_container_logs("prometheus")
        assert "fatal" not in logs.lower() and "level=fatal" not in logs.lower(), \
            f"prometheus has fatal errors in logs"

    def test_monitor_agent_no_fatal_errors(self):
        """Test monitor-agent has no fatal errors in logs"""
        logs = self._get_container_logs("monitor-agent")
        assert "FATAL" not in logs and "Traceback" not in logs, \
            f"monitor-agent has errors in logs"
