"""
Level 1: Volume mount tests
Tests that Docker volumes are properly configured
"""
import pytest


@pytest.mark.infrastructure
class TestDockerVolumes:
    """Test Docker volume configuration"""

    @pytest.fixture(autouse=True)
    def setup(self, docker_client):
        """Setup docker client"""
        self.docker = docker_client
        self.project_name = "claude-monitor"

    def _volume_exists(self, volume_name: str) -> bool:
        """Check if volume exists"""
        full_name = f"{self.project_name}_{volume_name}"
        try:
            self.docker.volumes.get(full_name)
            return True
        except Exception:
            return False

    def _get_volume(self, volume_name: str):
        """Get volume by name"""
        full_name = f"{self.project_name}_{volume_name}"
        try:
            return self.docker.volumes.get(full_name)
        except Exception:
            return None

    def _container_has_volume(self, service_name: str, volume_name: str, mount_path: str) -> bool:
        """Check if container has volume mounted at path"""
        full_volume_name = f"{self.project_name}_{volume_name}"
        container_name = f"{self.project_name}-{service_name}-1"

        try:
            container = self.docker.containers.get(container_name)
            mounts = container.attrs.get("Mounts", [])

            for mount in mounts:
                if mount.get("Type") == "volume":
                    if mount.get("Name") == full_volume_name:
                        if mount.get("Destination") == mount_path:
                            return True
            return False
        except Exception:
            return False

    def _container_has_any_mount_at_path(self, service_name: str, mount_path: str) -> bool:
        """Check if container has any mount at path"""
        container_name = f"{self.project_name}-{service_name}-1"

        try:
            container = self.docker.containers.get(container_name)
            mounts = container.attrs.get("Mounts", [])

            for mount in mounts:
                if mount.get("Destination") == mount_path:
                    return True
            return False
        except Exception:
            return False

    # ============================================================
    # Volume Existence Tests
    # ============================================================

    def test_app_logs_volume_exists(self):
        """Test app-logs volume exists"""
        assert self._volume_exists("app-logs"), \
            "app-logs volume should exist"

    def test_grafana_data_volume_exists(self):
        """Test grafana-data volume exists"""
        assert self._volume_exists("grafana-data"), \
            "grafana-data volume should exist"

    def test_agent_data_volume_exists(self):
        """Test agent-data volume exists"""
        assert self._volume_exists("agent-data"), \
            "agent-data volume should exist"

    # ============================================================
    # Volume Mount Tests - app-logs
    # ============================================================

    def test_spring_app_has_app_logs_volume(self):
        """Test spring-app has app-logs volume mounted"""
        assert self._container_has_volume("spring-app", "app-logs", "/var/log/app"), \
            "spring-app should have app-logs mounted at /var/log/app"

    def test_promtail_has_app_logs_volume(self):
        """Test promtail has app-logs volume mounted (read-only)"""
        assert self._container_has_volume("promtail", "app-logs", "/var/log/app"), \
            "promtail should have app-logs mounted at /var/log/app"

    # ============================================================
    # Volume Mount Tests - grafana-data
    # ============================================================

    def test_grafana_has_grafana_data_volume(self):
        """Test grafana has grafana-data volume mounted"""
        assert self._container_has_volume("grafana", "grafana-data", "/var/lib/grafana"), \
            "grafana should have grafana-data mounted at /var/lib/grafana"

    # ============================================================
    # Volume Mount Tests - agent-data
    # ============================================================

    def test_monitor_agent_has_agent_data_volume(self):
        """Test monitor-agent has agent-data volume mounted"""
        assert self._container_has_volume("monitor-agent", "agent-data", "/app/data"), \
            "monitor-agent should have agent-data mounted at /app/data"

    # ============================================================
    # Config Mount Tests
    # ============================================================

    def test_prometheus_has_config_mount(self):
        """Test prometheus has config file mounted"""
        assert self._container_has_any_mount_at_path("prometheus", "/etc/prometheus/prometheus.yml"), \
            "prometheus should have prometheus.yml mounted"

    def test_alertmanager_has_config_mount(self):
        """Test alertmanager has config file mounted"""
        assert self._container_has_any_mount_at_path("alertmanager", "/etc/alertmanager/alertmanager.yml"), \
            "alertmanager should have alertmanager.yml mounted"

    def test_loki_has_config_mount(self):
        """Test loki has config file mounted"""
        assert self._container_has_any_mount_at_path("loki", "/etc/loki/local-config.yaml"), \
            "loki should have loki-config.yml mounted"

    def test_promtail_has_config_mount(self):
        """Test promtail has config file mounted"""
        assert self._container_has_any_mount_at_path("promtail", "/etc/promtail/config.yml"), \
            "promtail should have promtail-config.yml mounted"

    # ============================================================
    # Aggregate Tests
    # ============================================================

    def test_all_required_volumes_exist(self):
        """Test all required volumes exist"""
        required_volumes = ["app-logs", "grafana-data", "agent-data"]

        missing = []
        for vol in required_volumes:
            if not self._volume_exists(vol):
                missing.append(vol)

        assert len(missing) == 0, \
            f"Following volumes are missing: {missing}"


@pytest.mark.infrastructure
class TestVolumePermissions:
    """Test volume read/write permissions"""

    @pytest.fixture(autouse=True)
    def setup(self, docker_client):
        """Setup docker client"""
        self.docker = docker_client
        self.project_name = "claude-monitor"

    def _exec_in_container(self, service_name: str, command: str) -> tuple[int, str]:
        """Execute command in container"""
        container_name = f"{self.project_name}-{service_name}-1"

        try:
            container = self.docker.containers.get(container_name)
            exit_code, output = container.exec_run(command)
            return exit_code, output.decode("utf-8")
        except Exception as e:
            return -1, str(e)

    def test_spring_app_can_write_logs(self):
        """Test spring-app can write to /var/log/app"""
        exit_code, output = self._exec_in_container(
            "spring-app",
            "touch /var/log/app/test-write.tmp"
        )
        assert exit_code == 0, \
            f"spring-app should be able to write to /var/log/app: {output}"

        # Cleanup
        self._exec_in_container("spring-app", "rm -f /var/log/app/test-write.tmp")

    def test_promtail_can_read_logs(self):
        """Test promtail can read from /var/log/app"""
        exit_code, output = self._exec_in_container(
            "promtail",
            "ls /var/log/app"
        )
        assert exit_code == 0, \
            f"promtail should be able to read /var/log/app: {output}"

    def test_monitor_agent_can_write_data(self):
        """Test monitor-agent can write to /app/data"""
        exit_code, output = self._exec_in_container(
            "monitor-agent",
            "touch /app/data/test-write.tmp"
        )
        assert exit_code == 0, \
            f"monitor-agent should be able to write to /app/data: {output}"

        # Cleanup
        self._exec_in_container("monitor-agent", "rm -f /app/data/test-write.tmp")

    def test_grafana_can_write_data(self):
        """Test grafana can write to /var/lib/grafana"""
        exit_code, output = self._exec_in_container(
            "grafana",
            "touch /var/lib/grafana/test-write.tmp"
        )
        assert exit_code == 0, \
            f"grafana should be able to write to /var/lib/grafana: {output}"

        # Cleanup
        self._exec_in_container("grafana", "rm -f /var/lib/grafana/test-write.tmp")
