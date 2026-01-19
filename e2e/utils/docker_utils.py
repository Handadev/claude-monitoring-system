"""
Docker Compose management utilities for E2E tests
"""
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import docker
from docker.models.containers import Container


@dataclass
class ContainerStatus:
    """Container status information"""
    name: str
    status: str
    health: Optional[str]
    running: bool


class DockerComposeManager:
    """Manage Docker Compose for E2E tests"""

    def __init__(self, compose_file: Path, project_name: str = "claude-monitor"):
        self.compose_file = compose_file
        self.project_name = project_name
        self.client = docker.from_env()

    def up(self, services: Optional[list[str]] = None, build: bool = False, detach: bool = True) -> bool:
        """Start Docker Compose services"""
        cmd = ["docker", "compose", "-f", str(self.compose_file), "-p", self.project_name, "up"]

        if detach:
            cmd.append("-d")
        if build:
            cmd.append("--build")
        if services:
            cmd.extend(services)

        result = subprocess.run(cmd, capture_output=True, text=True)
        return result.returncode == 0

    def down(self, volumes: bool = False, remove_orphans: bool = True) -> bool:
        """Stop Docker Compose services"""
        cmd = ["docker", "compose", "-f", str(self.compose_file), "-p", self.project_name, "down"]

        if volumes:
            cmd.append("-v")
        if remove_orphans:
            cmd.append("--remove-orphans")

        result = subprocess.run(cmd, capture_output=True, text=True)
        return result.returncode == 0

    def restart(self, service: str) -> bool:
        """Restart a specific service"""
        cmd = ["docker", "compose", "-f", str(self.compose_file), "-p", self.project_name, "restart", service]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return result.returncode == 0

    def logs(self, service: Optional[str] = None, tail: int = 100) -> str:
        """Get logs from services"""
        cmd = ["docker", "compose", "-f", str(self.compose_file), "-p", self.project_name, "logs", "--tail", str(tail)]

        if service:
            cmd.append(service)

        result = subprocess.run(cmd, capture_output=True, text=True)
        return result.stdout + result.stderr

    def ps(self) -> list[ContainerStatus]:
        """Get status of all containers"""
        containers = []
        try:
            for container in self.client.containers.list(all=True):
                if container.name.startswith(f"{self.project_name}-"):
                    health = None
                    if "Health" in container.attrs.get("State", {}):
                        health = container.attrs["State"]["Health"].get("Status")

                    containers.append(ContainerStatus(
                        name=container.name,
                        status=container.status,
                        health=health,
                        running=container.status == "running"
                    ))
        except docker.errors.DockerException:
            pass
        return containers

    def get_container(self, service_name: str) -> Optional[Container]:
        """Get container by service name"""
        container_name = f"{self.project_name}-{service_name}-1"
        try:
            return self.client.containers.get(container_name)
        except docker.errors.NotFound:
            return None

    def is_service_running(self, service_name: str) -> bool:
        """Check if a service is running"""
        container = self.get_container(service_name)
        return container is not None and container.status == "running"

    def is_service_healthy(self, service_name: str) -> bool:
        """Check if a service is healthy"""
        container = self.get_container(service_name)
        if container is None:
            return False

        if container.status != "running":
            return False

        # Check health if available
        state = container.attrs.get("State", {})
        if "Health" in state:
            return state["Health"].get("Status") == "healthy"

        # If no healthcheck, consider running as healthy
        return True

    def exec_in_container(self, service_name: str, command: str) -> tuple[int, str]:
        """Execute a command in a container"""
        container = self.get_container(service_name)
        if container is None:
            return -1, f"Container {service_name} not found"

        try:
            exit_code, output = container.exec_run(command)
            return exit_code, output.decode("utf-8")
        except docker.errors.DockerException as e:
            return -1, str(e)

    def get_container_ip(self, service_name: str, network: str) -> Optional[str]:
        """Get container IP address in a specific network"""
        container = self.get_container(service_name)
        if container is None:
            return None

        networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
        network_key = f"{self.project_name}_{network}"
        if network_key in networks:
            return networks[network_key].get("IPAddress")
        return None

    def network_exists(self, network_name: str) -> bool:
        """Check if a network exists"""
        full_name = f"{self.project_name}_{network_name}"
        try:
            self.client.networks.get(full_name)
            return True
        except docker.errors.NotFound:
            return False

    def volume_exists(self, volume_name: str) -> bool:
        """Check if a volume exists"""
        full_name = f"{self.project_name}_{volume_name}"
        try:
            self.client.volumes.get(full_name)
            return True
        except docker.errors.NotFound:
            return False

    def close(self):
        """Close Docker client"""
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
