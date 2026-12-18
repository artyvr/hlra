"""Bidirectional WebSocket <-> TCP bridge used by VNC and RDP sessions."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class VNCBridge:
    """Bridge a browser WebSocket to a raw TCP VNC server."""

    def __init__(self, *, host: str, port: int, connect_timeout: float = 15.0) -> None:
        self.host = host
        self.port = port
        self.connect_timeout = connect_timeout

    async def run(self, websocket: WebSocket) -> None:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), timeout=self.connect_timeout
            )
        except (OSError, TimeoutError) as exc:
            logger.warning("VNC bridge connection failed for %s:%s: %s", self.host, self.port, exc)
            with contextlib.suppress(Exception):
                await websocket.send_bytes(f"VNC connection failed: {exc}".encode())
                await websocket.close()
            return

        async def tcp_to_ws() -> None:
            while True:
                try:
                    data = await reader.read(65536)
                except (OSError, ConnectionError):
                    return
                if not data:
                    return
                try:
                    await websocket.send_bytes(data)
                except Exception:
                    return

        async def ws_to_tcp() -> None:
            while True:
                try:
                    message = await websocket.receive()
                except Exception:
                    return
                if message.get("type") == "websocket.disconnect":
                    return
                data = message.get("bytes")
                if data is None:
                    text = message.get("text")
                    if text is None:
                        continue
                    data = text.encode("utf-8")
                try:
                    writer.write(data)
                    await writer.drain()
                except (OSError, ConnectionError):
                    return

        sender = asyncio.create_task(tcp_to_ws())
        receiver = asyncio.create_task(ws_to_tcp())
        done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            with contextlib.suppress(Exception):
                task.result()
        writer.close()
        with contextlib.suppress(Exception):
            await writer.wait_closed()
        with contextlib.suppress(Exception):
            await websocket.close()
