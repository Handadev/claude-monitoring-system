"""
Level 1: Network connectivity tests
Tests that Docker networks are properly configured
"""
import pytest


@pytest.mark.infrastructure
class TestDockerNetworks:
    """Test Docker network configuration"""

    @pytest.fixture(autouse=True)
    def setup(self, docker_client):
        """Setup docker client"""
        self.docker = docker_client
        self.project_name = "claude-monitor"

    def _network_exists(self, network_name: str) -> bool:
        """Check if network exists"""
        full_name = f"{self.project_name}_{network_name}"
        try:
            self.docker.networks.get(full_name)
            return True
        except Exception:
            return False

    def _get_network(self, network_name: str):
        """Get network by name"""
        full_name = f"{self.project_name}_{network_name}"
        try:
            return self.docker.networks.get(full_name)
        except Exception:
            return None

    def _container_in_network(self, service_name: str, network_name: str) -> bool:
        """Check if container is connected to network"""
        full_network_name = f"{self.project_name}_{network_name}"
        container_name = f"{self.project_name}-{service_name}-1"

        try:
            container = self.docker.containers.get(container_name)
            networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
            return full_network_name in networks
        except Exception:
            return False

    # ============================================================
    # Network Existence Tests
    # ============================================================

    def test_app_network_exists(self):
        """Test app-network exists"""
        assert self._network_exists("app-network"), \
            "app-network should exist"

    def test_monitoring_network_exists(self):
        """Test monitoring-network exists"""
        assert self._network_exists("monitoring-network"), \
            "monitoring-network should exist"

    # ============================================================
    # Network Type Tests
    # ============================================================

    def test_app_network_is_bridge(self):
        """Test app-network is bridge type"""
        network = self._get_network("app-network")
        assert network is not None, "app-network should exist"
        assert network.attrs.get("Driver") == "bridge", \
            "app-network should be bridge type"

    def test_monitoring_network_is_bridge(self):
        """Test monitoring-network is bridge type"""
        network = self._get_network("monitoring-network")
        assert network is not None, "monitoring-network should exist"
        assert network.attrs.get("Driver") == "bridge", \
            "monitoring-network should be bridge type"

    # ============================================================
    # Container Network Connectivity Tests
    # ============================================================

    def test_spring_app_in_app_network(self):
        """Test spring-app is in app-network"""
        assert self._container_in_network("spring-app", "app-network"), \
            "spring-app should be in app-network"

    def test_spring_app_in_monitoring_network(self):
        """Test spring-app is in monitoring-network"""
        assert self._container_in_network("spring-app", "monitoring-network"), \
            "spring-app should be in monitoring-network"

    def test_promtail_in_app_network(self):
        """Test promtail is in app-network"""
        assert self._container_in_network("promtail", "app-network"), \
            "promtail should be in app-network"

    def test_promtail_in_monitoring_network(self):
        """Test promtail is in monitoring-network"""
        assert self._container_in_network("promtail", "monitoring-network"), \
            "promtail should be in monitoring-network"

    def test_prometheus_in_monitoring_network(self):
        """Test prometheus is in monitoring-network"""
        assert self._container_in_network("prometheus", "monitoring-network"), \
            "prometheus should be in monitoring-network"

    def test_alertmanager_in_monitoring_network(self):
        """Test alertmanager is in monitoring-network"""
        assert self._container_in_network("alertmanager", "monitoring-network"), \
            "alertmanager should be in monitoring-network"

    def test_loki_in_monitoring_network(self):
        """Test loki is in monitoring-network"""
        assert self._container_in_network("loki", "monitoring-network"), \
            "loki should be in monitoring-network"

    def test_grafana_in_monitoring_network(self):
        """Test grafana is in monitoring-network"""
        assert self._container_in_network("grafana", "monitoring-network"), \
            "grafana should be in monitoring-network"

    def test_monitor_agent_in_monitoring_network(self):
        """Test monitor-agent is in monitoring-network"""
        assert self._container_in_network("monitor-agent", "monitoring-network"), \
            "monitor-agent should be in monitoring-network"

    # ============================================================
    # Network Architecture Verification
    # ============================================================

    def test_app_network_containers(self):
        """Test correct containers are in app-network"""
        # According to architecture: spring-app, promtail
        expected = ["spring-app", "promtail"]

        for service in expected:
            assert self._container_in_network(service, "app-network"), \
                f"{service} should be in app-network"

    def test_monitoring_network_containers(self):
        """Test correct containers are in monitoring-network"""
        # According to architecture: all monitoring components
        expected = [
            "spring-app",
            "prometheus",
            "alertmanager",
            "loki",
            "promtail",
            "grafana",
            "monitor-agent"
        ]

        not_in_network = []
        for service in expected:
            if not self._container_in_network(service, "monitoring-network"):
                not_in_network.append(service)

        assert len(not_in_network) == 0, \
            f"Following containers should be in monitoring-network: {not_in_network}"
