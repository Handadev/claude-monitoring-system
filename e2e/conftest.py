"""
E2E Test Configuration and Fixtures
"""
import asyncio
import os
from pathlib import Path
from typing import AsyncGenerator, Generator

import docker
import httpx
import pytest
from dotenv import load_dotenv

# Load test environment variables
# Copy .env.test.example to .env.test and customize if needed
env_file = Path(__file__).parent / ".env.test"
if not env_file.exists():
    env_file = Path(__file__).parent / ".env.test.example"
load_dotenv(env_file)


# ============================================================
# Configuration
# ============================================================

class TestConfig:
    """Test configuration loaded from environment"""

    # Service URLs
    SPRING_APP_URL = os.getenv("SPRING_APP_URL", "http://localhost:8080")
    PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
    ALERTMANAGER_URL = os.getenv("ALERTMANAGER_URL", "http://localhost:9093")
    LOKI_URL = os.getenv("LOKI_URL", "http://localhost:3100")
    GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:3000")
    MONITOR_AGENT_URL = os.getenv("MONITOR_AGENT_URL", "http://localhost:8000")

    # Mock Server Ports
    MOCK_CLAUDE_API_PORT = int(os.getenv("MOCK_CLAUDE_API_PORT", "9999"))
    MOCK_SLACK_PORT = int(os.getenv("MOCK_SLACK_PORT", "9998"))
    MOCK_WEBHOOK_PORT = int(os.getenv("MOCK_WEBHOOK_PORT", "9997"))

    # Timeouts
    TEST_TIMEOUT = int(os.getenv("TEST_TIMEOUT", "120"))
    WAIT_FOR_SERVICES_TIMEOUT = int(os.getenv("WAIT_FOR_SERVICES_TIMEOUT", "60"))

    # Docker
    DOCKER_COMPOSE_FILE = os.getenv("DOCKER_COMPOSE_FILE", "../docker-compose.yml")
    PROJECT_ROOT = Path(__file__).parent.parent

    # Grafana
    GRAFANA_USER = os.getenv("GRAFANA_USER", "admin")
    GRAFANA_PASSWORD = os.getenv("GRAFANA_PASSWORD", "admin")

    # Test modes
    USE_MOCK_CLAUDE = os.getenv("USE_MOCK_CLAUDE", "true").lower() == "true"
    USE_MOCK_SLACK = os.getenv("USE_MOCK_SLACK", "true").lower() == "true"
    USE_MOCK_WEBHOOK = os.getenv("USE_MOCK_WEBHOOK", "true").lower() == "true"

    # Container names
    CONTAINERS = [
        "claude-monitor-spring-app-1",
        "claude-monitor-prometheus-1",
        "claude-monitor-alertmanager-1",
        "claude-monitor-loki-1",
        "claude-monitor-promtail-1",
        "claude-monitor-grafana-1",
        "claude-monitor-monitor-agent-1",
    ]

    # Networks
    NETWORKS = ["claude-monitor_app-network", "claude-monitor_monitoring-network"]

    # Volumes
    VOLUMES = ["claude-monitor_app-logs", "claude-monitor_grafana-data", "claude-monitor_agent-data"]


@pytest.fixture(scope="session")
def config() -> TestConfig:
    """Provide test configuration"""
    return TestConfig()


# ============================================================
# Docker Fixtures
# ============================================================

@pytest.fixture(scope="session")
def docker_client() -> Generator[docker.DockerClient, None, None]:
    """Provide Docker client"""
    client = docker.from_env()
    yield client
    client.close()


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Provide project root path"""
    return Path(__file__).parent.parent


# ============================================================
# HTTP Client Fixtures
# ============================================================

from utils.http_client import TestHttpClient


@pytest.fixture
def test_http_client() -> TestHttpClient:
    """Provide TestHttpClient for E2E scenario tests"""
    return TestHttpClient(base_url="")


@pytest.fixture
async def http_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """Provide async HTTP client for tests"""
    async with httpx.AsyncClient(timeout=30.0) as client:
        yield client


@pytest.fixture
def sync_http_client() -> Generator[httpx.Client, None, None]:
    """Provide sync HTTP client for tests"""
    with httpx.Client(timeout=30.0) as client:
        yield client


# ============================================================
# Service-specific Client Fixtures
# ============================================================

@pytest.fixture
async def spring_app_client(config: TestConfig) -> AsyncGenerator[httpx.AsyncClient, None]:
    """HTTP client for Spring App"""
    async with httpx.AsyncClient(base_url=config.SPRING_APP_URL, timeout=30.0) as client:
        yield client


@pytest.fixture
async def prometheus_client(config: TestConfig) -> AsyncGenerator[httpx.AsyncClient, None]:
    """HTTP client for Prometheus"""
    async with httpx.AsyncClient(base_url=config.PROMETHEUS_URL, timeout=30.0) as client:
        yield client


@pytest.fixture
async def loki_client(config: TestConfig) -> AsyncGenerator[httpx.AsyncClient, None]:
    """HTTP client for Loki"""
    async with httpx.AsyncClient(base_url=config.LOKI_URL, timeout=30.0) as client:
        yield client


@pytest.fixture
async def alertmanager_client(config: TestConfig) -> AsyncGenerator[httpx.AsyncClient, None]:
    """HTTP client for Alertmanager"""
    async with httpx.AsyncClient(base_url=config.ALERTMANAGER_URL, timeout=30.0) as client:
        yield client


@pytest.fixture
async def grafana_client(config: TestConfig) -> AsyncGenerator[httpx.AsyncClient, None]:
    """HTTP client for Grafana with auth"""
    async with httpx.AsyncClient(
        base_url=config.GRAFANA_URL,
        timeout=30.0,
        auth=(config.GRAFANA_USER, config.GRAFANA_PASSWORD)
    ) as client:
        yield client


@pytest.fixture
async def monitor_agent_client(config: TestConfig) -> AsyncGenerator[httpx.AsyncClient, None]:
    """HTTP client for Monitor Agent"""
    async with httpx.AsyncClient(base_url=config.MONITOR_AGENT_URL, timeout=30.0) as client:
        yield client


# ============================================================
# Mock Server Fixtures
# ============================================================

@pytest.fixture(scope="session")
def mock_claude_url(config: TestConfig) -> str:
    """URL for mock Claude API server"""
    return f"http://localhost:{config.MOCK_CLAUDE_API_PORT}"


@pytest.fixture(scope="session")
def mock_slack_url(config: TestConfig) -> str:
    """URL for mock Slack webhook server"""
    return f"http://localhost:{config.MOCK_SLACK_PORT}"


@pytest.fixture(scope="session")
def mock_webhook_url(config: TestConfig) -> str:
    """URL for mock custom webhook server"""
    return f"http://localhost:{config.MOCK_WEBHOOK_PORT}"


# ============================================================
# Utility Fixtures
# ============================================================

@pytest.fixture
def anyio_backend():
    """Specify the async backend"""
    return "asyncio"
