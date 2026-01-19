"""
Mock Custom Webhook Server for E2E tests
Simulates a custom webhook endpoint for alert notifications
"""
import asyncio
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


@dataclass
class WebhookPayload:
    """Recorded webhook payload"""
    timestamp: float
    method: str
    path: str
    headers: dict[str, str]
    body: Any
    query_params: dict[str, str]


class MockWebhookServer:
    """Mock server for custom webhooks"""

    def __init__(self, port: int = 9997):
        self.port = port
        self.app = FastAPI(title="Mock Webhook Server")
        self.payloads: list[WebhookPayload] = []
        self.should_fail = False
        self.fail_status = 500
        self.response_body = {"status": "received"}
        self.response_delay_ms = 0
        self._server = None

        self._setup_routes()

    def _setup_routes(self):
        """Setup webhook routes"""

        @self.app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
        async def catch_all(path: str, request: Request):
            """Catch-all webhook endpoint"""
            # Skip health and control endpoints
            if path in ["health", "payloads", "config", "reset"]:
                return await self._handle_control_endpoint(path, request)

            return await self._handle_webhook(path, request)

        @self.app.get("/health")
        async def health():
            """Health check endpoint"""
            return {"status": "healthy"}

        @self.app.get("/payloads")
        async def get_payloads():
            """Get recorded payloads (for test assertions)"""
            return {
                "payloads": [
                    {
                        "timestamp": p.timestamp,
                        "method": p.method,
                        "path": p.path,
                        "headers": p.headers,
                        "body": p.body,
                        "query_params": p.query_params
                    }
                    for p in self.payloads
                ],
                "count": len(self.payloads)
            }

        @self.app.post("/config")
        async def configure(request: Request):
            """Configure mock behavior"""
            body = await request.json()
            if "should_fail" in body:
                self.should_fail = body["should_fail"]
            if "fail_status" in body:
                self.fail_status = body["fail_status"]
            if "response_body" in body:
                self.response_body = body["response_body"]
            if "response_delay_ms" in body:
                self.response_delay_ms = body["response_delay_ms"]
            return {"status": "configured"}

        @self.app.post("/reset")
        async def reset():
            """Reset mock state"""
            self.payloads.clear()
            self.should_fail = False
            self.response_body = {"status": "received"}
            self.response_delay_ms = 0
            return {"status": "reset"}

    async def _handle_control_endpoint(self, path: str, request: Request):
        """Handle control endpoints"""
        if path == "health":
            return {"status": "healthy"}
        elif path == "payloads":
            return {
                "payloads": [
                    {
                        "timestamp": p.timestamp,
                        "method": p.method,
                        "path": p.path,
                        "body": p.body
                    }
                    for p in self.payloads
                ],
                "count": len(self.payloads)
            }
        elif path == "config" and request.method == "POST":
            body = await request.json()
            if "should_fail" in body:
                self.should_fail = body["should_fail"]
            return {"status": "configured"}
        elif path == "reset" and request.method == "POST":
            self.payloads.clear()
            self.should_fail = False
            return {"status": "reset"}

        # If not a control operation, treat as webhook
        return await self._handle_webhook(path, request)

    async def _handle_webhook(self, path: str, request: Request) -> JSONResponse:
        """Handle incoming webhook request"""
        # Simulate delay if configured
        if self.response_delay_ms > 0:
            await asyncio.sleep(self.response_delay_ms / 1000)

        if self.should_fail:
            return JSONResponse(
                content={"error": "mock_error"},
                status_code=self.fail_status
            )

        try:
            body = await request.json()
        except Exception:
            body = await request.body()
            body = body.decode("utf-8") if body else None

        payload = WebhookPayload(
            timestamp=time.time(),
            method=request.method,
            path=f"/{path}",
            headers=dict(request.headers),
            body=body,
            query_params=dict(request.query_params)
        )
        self.payloads.append(payload)

        return JSONResponse(content=self.response_body, status_code=200)

    def configure_failure(self, status: int = 500):
        """Configure mock to return errors"""
        self.should_fail = True
        self.fail_status = status

    def configure_response(self, body: Any, delay_ms: int = 0):
        """Configure mock response"""
        self.response_body = body
        self.response_delay_ms = delay_ms

    def reset(self):
        """Reset mock state"""
        self.payloads.clear()
        self.should_fail = False
        self.response_body = {"status": "received"}
        self.response_delay_ms = 0

    def get_payload_count(self) -> int:
        """Get number of payloads received"""
        return len(self.payloads)

    def get_last_payload(self) -> Optional[WebhookPayload]:
        """Get last payload received"""
        return self.payloads[-1] if self.payloads else None

    def get_payloads_by_path(self, path: str) -> list[WebhookPayload]:
        """Get payloads by path"""
        return [p for p in self.payloads if p.path == path]

    def get_payloads_containing(self, key: str, value: Any) -> list[WebhookPayload]:
        """Get payloads containing specific key-value in body"""
        result = []
        for p in self.payloads:
            if isinstance(p.body, dict) and p.body.get(key) == value:
                result.append(p)
        return result

    async def start(self):
        """Start the mock server"""
        config = uvicorn.Config(self.app, host="0.0.0.0", port=self.port, log_level="warning")
        self._server = uvicorn.Server(config)
        await self._server.serve()

    def start_background(self):
        """Start server in background thread"""
        def run():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self.start())

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    async def stop(self):
        """Stop the mock server"""
        if self._server:
            self._server.should_exit = True


@asynccontextmanager
async def mock_webhook_server(port: int = 9997):
    """Context manager for mock webhook server"""
    server = MockWebhookServer(port=port)

    def run_server():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        config = uvicorn.Config(server.app, host="0.0.0.0", port=port, log_level="warning")
        server_instance = uvicorn.Server(config)
        loop.run_until_complete(server_instance.serve())

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()

    # Wait for server to be ready
    import httpx
    for _ in range(50):
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(f"http://localhost:{port}/health")
                if resp.status_code == 200:
                    break
        except Exception:
            pass
        await asyncio.sleep(0.1)

    try:
        yield server
    finally:
        await server.stop()
