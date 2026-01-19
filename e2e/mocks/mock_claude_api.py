"""
Mock Claude API Server for E2E tests
Simulates Claude API responses without actual API calls
"""
import json
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Optional

import uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse


@dataclass
class MockClaudeResponse:
    """Mock response configuration"""
    severity: str = "medium"
    category: str = "performance"
    summary: str = "Mock analysis result"
    root_cause: str = "This is a mock root cause analysis"
    recommendations: list[str] = field(default_factory=lambda: ["Mock recommendation 1", "Mock recommendation 2"])
    delay_ms: int = 100  # Simulate API latency


def create_mock_claude_response(
    severity: str = "medium",
    category: str = "performance",
    summary: str = "Mock analysis detected an issue",
    root_cause: str = "Mock root cause analysis",
    recommendations: Optional[list[str]] = None
) -> dict:
    """Create a mock Claude API response"""
    if recommendations is None:
        recommendations = ["Review the affected component", "Monitor for recurrence"]

    return {
        "id": f"msg_{uuid.uuid4().hex[:24]}",
        "type": "message",
        "role": "assistant",
        "content": [
            {
                "type": "text",
                "text": json.dumps({
                    "severity": severity,
                    "category": category,
                    "summary": summary,
                    "root_cause": root_cause,
                    "recommendations": recommendations,
                    "confidence": 0.85,
                    "analyzed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                })
            }
        ],
        "model": "claude-3-haiku-20240307",
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {
            "input_tokens": 150,
            "output_tokens": 100
        }
    }


class MockClaudeApiServer:
    """Mock server for Claude API"""

    def __init__(self, port: int = 9999):
        self.port = port
        self.app = FastAPI(title="Mock Claude API")
        self.requests: list[dict] = []
        self.response_config = MockClaudeResponse()
        self.should_fail = False
        self.fail_status = 500
        self.fail_message = "Internal server error"
        self._server = None

        self._setup_routes()

    def _setup_routes(self):
        """Setup API routes"""

        @self.app.post("/v1/messages")
        async def create_message(request: Request):
            """Mock Claude messages endpoint"""
            body = await request.json()
            self.requests.append({
                "timestamp": time.time(),
                "body": body
            })

            # Simulate failure if configured
            if self.should_fail:
                raise HTTPException(status_code=self.fail_status, detail=self.fail_message)

            # Simulate latency
            if self.response_config.delay_ms > 0:
                await asyncio.sleep(self.response_config.delay_ms / 1000)

            # Determine response based on input
            messages = body.get("messages", [])
            user_content = ""
            for msg in messages:
                if msg.get("role") == "user":
                    content = msg.get("content", "")
                    if isinstance(content, list):
                        for c in content:
                            if c.get("type") == "text":
                                user_content += c.get("text", "")
                    else:
                        user_content += content

            # Customize response based on content
            severity = self.response_config.severity
            category = self.response_config.category

            if "error" in user_content.lower() or "exception" in user_content.lower():
                severity = "high"
                category = "error"
            elif "slow" in user_content.lower() or "latency" in user_content.lower():
                severity = "medium"
                category = "performance"
            elif "memory" in user_content.lower():
                severity = "high"
                category = "resource"

            return JSONResponse(content=create_mock_claude_response(
                severity=severity,
                category=category,
                summary=self.response_config.summary,
                root_cause=self.response_config.root_cause,
                recommendations=self.response_config.recommendations
            ))

        @self.app.get("/health")
        async def health():
            """Health check endpoint"""
            return {"status": "healthy"}

        @self.app.get("/requests")
        async def get_requests():
            """Get recorded requests (for test assertions)"""
            return {"requests": self.requests, "count": len(self.requests)}

        @self.app.post("/config")
        async def configure(request: Request):
            """Configure mock behavior"""
            body = await request.json()

            if "severity" in body:
                self.response_config.severity = body["severity"]
            if "category" in body:
                self.response_config.category = body["category"]
            if "summary" in body:
                self.response_config.summary = body["summary"]
            if "root_cause" in body:
                self.response_config.root_cause = body["root_cause"]
            if "recommendations" in body:
                self.response_config.recommendations = body["recommendations"]
            if "delay_ms" in body:
                self.response_config.delay_ms = body["delay_ms"]
            if "should_fail" in body:
                self.should_fail = body["should_fail"]
            if "fail_status" in body:
                self.fail_status = body["fail_status"]
            if "fail_message" in body:
                self.fail_message = body["fail_message"]

            return {"status": "configured"}

        @self.app.post("/reset")
        async def reset():
            """Reset mock state"""
            self.requests.clear()
            self.response_config = MockClaudeResponse()
            self.should_fail = False
            return {"status": "reset"}

    def configure_response(
        self,
        severity: str = None,
        category: str = None,
        summary: str = None,
        root_cause: str = None,
        recommendations: list[str] = None,
        delay_ms: int = None
    ):
        """Configure mock response"""
        if severity:
            self.response_config.severity = severity
        if category:
            self.response_config.category = category
        if summary:
            self.response_config.summary = summary
        if root_cause:
            self.response_config.root_cause = root_cause
        if recommendations:
            self.response_config.recommendations = recommendations
        if delay_ms is not None:
            self.response_config.delay_ms = delay_ms

    def configure_failure(self, status: int = 500, message: str = "Internal server error"):
        """Configure mock to return errors"""
        self.should_fail = True
        self.fail_status = status
        self.fail_message = message

    def reset(self):
        """Reset mock state"""
        self.requests.clear()
        self.response_config = MockClaudeResponse()
        self.should_fail = False

    def get_request_count(self) -> int:
        """Get number of requests received"""
        return len(self.requests)

    def get_last_request(self) -> Optional[dict]:
        """Get last request received"""
        return self.requests[-1] if self.requests else None

    async def start(self):
        """Start the mock server"""
        import asyncio
        config = uvicorn.Config(self.app, host="0.0.0.0", port=self.port, log_level="warning")
        self._server = uvicorn.Server(config)
        await self._server.serve()

    def start_background(self):
        """Start server in background thread"""
        import asyncio
        import threading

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


# Import asyncio at module level for use in routes
import asyncio


@asynccontextmanager
async def mock_claude_api_server(port: int = 9999):
    """Context manager for mock Claude API server"""
    import asyncio
    import threading

    server = MockClaudeApiServer(port=port)

    # Start in background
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
