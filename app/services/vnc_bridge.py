from __future__ import annotations

import asyncio
import contextlib

from fastapi import WebSocket


class VNCBridge:
    """Bridge a browser websocket to a raw TCP VNC server (for noVNC)."""

    def __init__(self, *, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def run(self, websocket: WebSocket) -> None:
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), timeout=15
            )
        except Exception as exc:
            await websocket.send_text(f"VNC connection failed: {exc}")
            await websocket.close()
            return

        assert self._reader is not None
        assert self._writer is not None
        reader = self._reader
        writer = self._writer

        async def tcp_to_ws() -> None:
            while True:
                try:
                    data = await reader.read(65536)
                except Exception:
                    break
                if not data:
                    break
                try:
                    await websocket.send_bytes(data)
                except Exception:
                    break

        async def ws_to_tcp() -> None:
            while True:
                try:
                    message = await websocket.receive()
                except Exception:
                    break
                if message.get("type") == "websocket.disconnect":
                    break
                data = message.get("bytes")
                if data is None:
                    text = message.get("text")
                    if text is None:
                        continue
                    data = text.encode("utf-8")
                try:
                    writer.write(data)
                    await writer.drain()
                except Exception:
                    break

        sender = asyncio.create_task(tcp_to_ws())
        receiver = asyncio.create_task(ws_to_tcp())
        done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            with contextlib.suppress(Exception):
                task.result()
        with contextlib.suppress(Exception):
            writer.close()
            await writer.wait_closed()
        with contextlib.suppress(Exception):
            await websocket.close()
