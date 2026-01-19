"""
Wait utilities for E2E tests
"""
import asyncio
import time
from typing import Callable, Optional, TypeVar

import httpx
from tenacity import (
    retry,
    stop_after_delay,
    wait_exponential,
    retry_if_exception_type,
    RetryError
)

T = TypeVar("T")


class WaitTimeoutError(Exception):
    """Raised when wait times out"""
    pass


async def wait_for_condition(
    condition: Callable[[], bool],
    timeout: float = 60.0,
    interval: float = 1.0,
    description: str = "condition"
) -> bool:
    """
    Wait for a condition to be true.

    Args:
        condition: Callable that returns True when condition is met
        timeout: Maximum time to wait in seconds
        interval: Time between checks in seconds
        description: Description for error messages

    Returns:
        True if condition was met

    Raises:
        WaitTimeoutError: If timeout is reached
    """
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            if condition():
                return True
        except Exception:
            pass
        await asyncio.sleep(interval)

    raise WaitTimeoutError(f"Timeout waiting for {description} after {timeout}s")


async def wait_for_condition_async(
    condition: Callable[[], T],
    timeout: float = 60.0,
    interval: float = 1.0,
    description: str = "condition"
) -> T:
    """
    Wait for an async condition to return a truthy value.

    Args:
        condition: Async callable that returns a value
        timeout: Maximum time to wait in seconds
        interval: Time between checks in seconds
        description: Description for error messages

    Returns:
        The truthy value returned by condition

    Raises:
        WaitTimeoutError: If timeout is reached
    """
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            result = await condition()
            if result:
                return result
        except Exception:
            pass
        await asyncio.sleep(interval)

    raise WaitTimeoutError(f"Timeout waiting for {description} after {timeout}s")


def wait_for_condition_sync(
    condition: Callable[[], bool],
    timeout: float = 60.0,
    interval: float = 1.0,
    description: str = "condition"
) -> bool:
    """
    Sync version of wait_for_condition.
    """
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            if condition():
                return True
        except Exception:
            pass
        time.sleep(interval)

    raise WaitTimeoutError(f"Timeout waiting for {description} after {timeout}s")


async def wait_for_service(
    url: str,
    path: str = "/",
    timeout: float = 60.0,
    interval: float = 2.0,
    expected_status: Optional[int] = None
) -> bool:
    """
    Wait for an HTTP service to be available.

    Args:
        url: Base URL of the service
        path: Path to check
        timeout: Maximum time to wait in seconds
        interval: Time between checks in seconds
        expected_status: Expected HTTP status code (default: 2xx)

    Returns:
        True if service is available

    Raises:
        WaitTimeoutError: If timeout is reached
    """
    full_url = f"{url.rstrip('/')}{path}"

    async def check_service() -> bool:
        async with httpx.AsyncClient(timeout=5.0) as client:
            try:
                response = await client.get(full_url)
                if expected_status:
                    return response.status_code == expected_status
                return 200 <= response.status_code < 300
            except httpx.HTTPError:
                return False

    return await wait_for_condition(
        lambda: asyncio.get_event_loop().run_until_complete(check_service()),
        timeout=timeout,
        interval=interval,
        description=f"service at {full_url}"
    )


def wait_for_service_sync(
    url: str,
    path: str = "/",
    timeout: float = 60.0,
    interval: float = 2.0,
    expected_status: Optional[int] = None
) -> bool:
    """
    Sync version of wait_for_service.
    """
    full_url = f"{url.rstrip('/')}{path}"

    def check_service() -> bool:
        try:
            with httpx.Client(timeout=5.0) as client:
                response = client.get(full_url)
                if expected_status:
                    return response.status_code == expected_status
                return 200 <= response.status_code < 300
        except httpx.HTTPError:
            return False

    return wait_for_condition_sync(
        check_service,
        timeout=timeout,
        interval=interval,
        description=f"service at {full_url}"
    )


async def wait_for_all_services(
    services: dict[str, dict],
    timeout: float = 120.0
) -> dict[str, bool]:
    """
    Wait for multiple services to be available.

    Args:
        services: Dict of service_name -> {"url": str, "path": str, "expected_status": int}
        timeout: Maximum time to wait for all services

    Returns:
        Dict of service_name -> success status
    """
    results = {}

    async def wait_for_one(name: str, config: dict):
        try:
            await wait_for_service(
                url=config["url"],
                path=config.get("path", "/"),
                timeout=timeout,
                expected_status=config.get("expected_status")
            )
            results[name] = True
        except WaitTimeoutError:
            results[name] = False

    await asyncio.gather(*[
        wait_for_one(name, config)
        for name, config in services.items()
    ])

    return results


@retry(
    stop=stop_after_delay(60),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((httpx.HTTPError, ConnectionError))
)
async def retry_request(
    method: str,
    url: str,
    **kwargs
) -> httpx.Response:
    """
    Retry an HTTP request with exponential backoff.

    Args:
        method: HTTP method
        url: URL to request
        **kwargs: Additional arguments for httpx

    Returns:
        httpx.Response
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        return await client.request(method, url, **kwargs)


async def wait_for_log_entry(
    loki_url: str,
    query: str,
    timeout: float = 60.0,
    interval: float = 2.0
) -> bool:
    """
    Wait for a log entry to appear in Loki.

    Args:
        loki_url: Loki base URL
        query: LogQL query
        timeout: Maximum time to wait
        interval: Time between checks

    Returns:
        True if log entry found
    """
    async def check_logs() -> bool:
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(
                    f"{loki_url}/loki/api/v1/query",
                    params={"query": query, "limit": 1}
                )
                if response.status_code == 200:
                    data = response.json()
                    result = data.get("data", {}).get("result", [])
                    return len(result) > 0
            except Exception:
                pass
            return False

    return await wait_for_condition(
        lambda: asyncio.get_event_loop().run_until_complete(check_logs()),
        timeout=timeout,
        interval=interval,
        description=f"log entry matching '{query}'"
    )


async def wait_for_metric(
    prometheus_url: str,
    query: str,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
    timeout: float = 60.0,
    interval: float = 2.0
) -> bool:
    """
    Wait for a Prometheus metric to meet criteria.

    Args:
        prometheus_url: Prometheus base URL
        query: PromQL query
        min_value: Minimum expected value (inclusive)
        max_value: Maximum expected value (inclusive)
        timeout: Maximum time to wait
        interval: Time between checks

    Returns:
        True if metric meets criteria
    """
    async def check_metric() -> bool:
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(
                    f"{prometheus_url}/api/v1/query",
                    params={"query": query}
                )
                if response.status_code == 200:
                    data = response.json()
                    result = data.get("data", {}).get("result", [])
                    if result:
                        value = float(result[0].get("value", [0, 0])[1])
                        if min_value is not None and value < min_value:
                            return False
                        if max_value is not None and value > max_value:
                            return False
                        return True
            except Exception:
                pass
            return False

    return await wait_for_condition(
        lambda: asyncio.get_event_loop().run_until_complete(check_metric()),
        timeout=timeout,
        interval=interval,
        description=f"metric '{query}' within range"
    )
