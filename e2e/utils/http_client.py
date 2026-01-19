"""
HTTP client utilities for E2E tests
"""
from dataclasses import dataclass
from typing import Any, Optional

import httpx


@dataclass
class HttpResponse:
    """HTTP response wrapper"""
    status_code: int
    body: Any
    headers: dict[str, str]
    elapsed_ms: float

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    def json(self) -> Any:
        """Get body as JSON (method for compatibility with httpx)"""
        return self.body if isinstance(self.body, (dict, list)) else None


class TestHttpClient:
    """HTTP client for E2E tests with convenience methods"""

    def __init__(self, base_url: str, timeout: float = 30.0, auth: Optional[tuple[str, str]] = None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.auth = auth
        self._client: Optional[httpx.AsyncClient] = None
        self._sync_client: Optional[httpx.Client] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create async HTTP client"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                auth=self.auth
            )
        return self._client

    def _get_sync_client(self) -> httpx.Client:
        """Get or create sync HTTP client"""
        if self._sync_client is None or self._sync_client.is_closed:
            self._sync_client = httpx.Client(
                base_url=self.base_url,
                timeout=self.timeout,
                auth=self.auth
            )
        return self._sync_client

    def _to_response(self, resp: httpx.Response) -> HttpResponse:
        """Convert httpx response to HttpResponse"""
        try:
            body = resp.json()
        except Exception:
            body = resp.text

        return HttpResponse(
            status_code=resp.status_code,
            body=body,
            headers=dict(resp.headers),
            elapsed_ms=resp.elapsed.total_seconds() * 1000
        )

    # ============================================================
    # Async methods
    # ============================================================

    async def get(self, path: str, params: Optional[dict] = None, headers: Optional[dict] = None,
                  timeout: Optional[float] = None) -> HttpResponse:
        """Async GET request"""
        client = await self._get_client()
        req_timeout = timeout or self.timeout
        resp = await client.get(path, params=params, headers=headers, timeout=req_timeout)
        return self._to_response(resp)

    async def post(self, path: str, json: Optional[dict] = None, data: Optional[dict] = None,
                   headers: Optional[dict] = None) -> HttpResponse:
        """Async POST request"""
        client = await self._get_client()
        resp = await client.post(path, json=json, data=data, headers=headers)
        return self._to_response(resp)

    async def put(self, path: str, json: Optional[dict] = None, headers: Optional[dict] = None) -> HttpResponse:
        """Async PUT request"""
        client = await self._get_client()
        resp = await client.put(path, json=json, headers=headers)
        return self._to_response(resp)

    async def delete(self, path: str, headers: Optional[dict] = None) -> HttpResponse:
        """Async DELETE request"""
        client = await self._get_client()
        resp = await client.delete(path, headers=headers)
        return self._to_response(resp)

    # ============================================================
    # Sync methods
    # ============================================================

    def get_sync(self, path: str, params: Optional[dict] = None, headers: Optional[dict] = None) -> HttpResponse:
        """Sync GET request"""
        client = self._get_sync_client()
        resp = client.get(path, params=params, headers=headers)
        return self._to_response(resp)

    def post_sync(self, path: str, json: Optional[dict] = None, data: Optional[dict] = None,
                  headers: Optional[dict] = None) -> HttpResponse:
        """Sync POST request"""
        client = self._get_sync_client()
        resp = client.post(path, json=json, data=data, headers=headers)
        return self._to_response(resp)

    # ============================================================
    # Health check methods
    # ============================================================

    async def health_check(self, path: str = "/health") -> bool:
        """Check if service is healthy"""
        try:
            resp = await self.get(path)
            return resp.ok
        except Exception:
            return False

    def health_check_sync(self, path: str = "/health") -> bool:
        """Sync health check"""
        try:
            resp = self.get_sync(path)
            return resp.ok
        except Exception:
            return False

    # ============================================================
    # Prometheus-specific methods
    # ============================================================

    async def prometheus_query(self, query: str) -> HttpResponse:
        """Execute Prometheus instant query"""
        return await self.get("/api/v1/query", params={"query": query})

    async def prometheus_query_range(self, query: str, start: str, end: str, step: str) -> HttpResponse:
        """Execute Prometheus range query"""
        return await self.get("/api/v1/query_range", params={
            "query": query,
            "start": start,
            "end": end,
            "step": step
        })

    async def prometheus_targets(self) -> HttpResponse:
        """Get Prometheus targets"""
        return await self.get("/api/v1/targets")

    # ============================================================
    # Loki-specific methods
    # ============================================================

    async def loki_query(self, query: str, limit: int = 100) -> HttpResponse:
        """Execute Loki log query"""
        return await self.get("/loki/api/v1/query", params={"query": query, "limit": limit})

    async def loki_query_range(self, query: str, start: str, end: str, limit: int = 100) -> HttpResponse:
        """Execute Loki range query"""
        return await self.get("/loki/api/v1/query_range", params={
            "query": query,
            "start": start,
            "end": end,
            "limit": limit
        })

    async def loki_labels(self) -> HttpResponse:
        """Get Loki labels"""
        return await self.get("/loki/api/v1/labels")

    # ============================================================
    # Lifecycle
    # ============================================================

    async def close(self):
        """Close async client"""
        if self._client:
            await self._client.aclose()
            self._client = None

    def close_sync(self):
        """Close sync client"""
        if self._sync_client:
            self._sync_client.close()
            self._sync_client = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close_sync()
