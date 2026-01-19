"""
Mock Slack Webhook Server for E2E tests
Simulates Slack incoming webhook endpoint
"""
import asyncio
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Optional

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


@dataclass
class SlackMessage:
    """Recorded Slack message"""
    timestamp: float
    text: Optional[str]
    blocks: Optional[list]
    attachments: Optional[list]
    channel: Optional[str]
    username: Optional[str]
    icon_emoji: Optional[str]
    raw_payload: dict


class MockSlackServer:
    """Mock server for Slack webhooks"""

    def __init__(self, port: int = 9998):
        self.port = port
        self.app = FastAPI(title="Mock Slack Webhook")
        self.messages: list[SlackMessage] = []
        self.should_fail = False
        self.fail_status = 500
        self._server = None

        self._setup_routes()

    def _setup_routes(self):
        """Setup webhook routes"""

        @self.app.post("/services/{team_id}/{channel_id}/{token}")
        async def webhook_endpoint(team_id: str, channel_id: str, token: str, request: Request):
            """Mock Slack webhook endpoint"""
            return await self._handle_webhook(request)

        @self.app.post("/webhook")
        async def simple_webhook(request: Request):
            """Simple webhook endpoint for testing"""
            return await self._handle_webhook(request)

        @self.app.get("/health")
        async def health():
            """Health check endpoint"""
            return {"status": "healthy"}

        @self.app.get("/messages")
        async def get_messages():
            """Get recorded messages (for test assertions)"""
            return {
                "messages": [
                    {
                        "timestamp": m.timestamp,
                        "text": m.text,
                        "blocks": m.blocks,
                        "attachments": m.attachments,
                        "channel": m.channel,
                        "username": m.username
                    }
                    for m in self.messages
                ],
                "count": len(self.messages)
            }

        @self.app.post("/config")
        async def configure(request: Request):
            """Configure mock behavior"""
            body = await request.json()
            if "should_fail" in body:
                self.should_fail = body["should_fail"]
            if "fail_status" in body:
                self.fail_status = body["fail_status"]
            return {"status": "configured"}

        @self.app.post("/reset")
        async def reset():
            """Reset mock state"""
            self.messages.clear()
            self.should_fail = False
            return {"status": "reset"}

    async def _handle_webhook(self, request: Request) -> JSONResponse:
        """Handle incoming webhook request"""
        if self.should_fail:
            return JSONResponse(
                content={"error": "mock_error"},
                status_code=self.fail_status
            )

        try:
            body = await request.json()
        except Exception:
            body = {}

        message = SlackMessage(
            timestamp=time.time(),
            text=body.get("text"),
            blocks=body.get("blocks"),
            attachments=body.get("attachments"),
            channel=body.get("channel"),
            username=body.get("username"),
            icon_emoji=body.get("icon_emoji"),
            raw_payload=body
        )
        self.messages.append(message)

        # Slack returns "ok" on success
        return JSONResponse(content="ok", status_code=200)

    def configure_failure(self, status: int = 500):
        """Configure mock to return errors"""
        self.should_fail = True
        self.fail_status = status

    def reset(self):
        """Reset mock state"""
        self.messages.clear()
        self.should_fail = False

    def get_message_count(self) -> int:
        """Get number of messages received"""
        return len(self.messages)

    def get_last_message(self) -> Optional[SlackMessage]:
        """Get last message received"""
        return self.messages[-1] if self.messages else None

    def get_messages_containing(self, text: str) -> list[SlackMessage]:
        """Get messages containing specific text"""
        result = []
        for msg in self.messages:
            if msg.text and text.lower() in msg.text.lower():
                result.append(msg)
            elif msg.blocks:
                for block in msg.blocks:
                    if "text" in block:
                        block_text = block["text"]
                        if isinstance(block_text, dict):
                            block_text = block_text.get("text", "")
                        if text.lower() in block_text.lower():
                            result.append(msg)
                            break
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
async def mock_slack_server(port: int = 9998):
    """Context manager for mock Slack server"""
    server = MockSlackServer(port=port)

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
