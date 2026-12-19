from __future__ import annotations

import asyncio
import contextlib

import paramiko
from fastapi import WebSocket


class SSHBridge:
    """Bridge a browser websocket to an SSH shell channel via paramiko."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        cols: int = 120,
        rows: int = 32,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.cols = cols
        self.rows = rows
        self._client: paramiko.SSHClient | None = None
        self._channel: paramiko.Channel | None = None

    def _connect(self) -> paramiko.Channel:
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            hostname=self.host,
            port=self.port,
            username=self.username,
            password=self.password or None,
            look_for_keys=False,
            allow_agent=False,
            timeout=15,
            banner_timeout=15,
            auth_timeout=15,
        )
        channel = client.invoke_shell(term="xterm-256color", width=self.cols, height=self.rows)
        # Use a short timeout so recv() wakes periodically and the bridge can
        # notice channel close; a 0.0 timeout would make recv() fail immediately.
        channel.settimeout(1.0)
        self._client = client
        self._channel = channel
        return channel

    def close(self) -> None:
        if self._channel is not None:
            with contextlib.suppress(Exception):
                self._channel.close()
        if self._client is not None:
            with contextlib.suppress(Exception):
                self._client.close()

    async def run(self, websocket: WebSocket) -> None:
        loop = asyncio.get_running_loop()
        try:
            channel = await loop.run_in_executor(None, self._connect)
        except Exception as exc:
            await websocket.send_json({"type": "error", "message": f"SSH connection failed: {exc}"})
            await websocket.close()
            return

        await websocket.send_json({"type": "status", "message": "connected"})

        async def ssh_to_ws() -> None:
            while True:
                try:
                    data = await loop.run_in_executor(None, channel.recv, 4096)
                except TimeoutError:
                    # No data available right now; keep polling until the channel closes.
                    if channel.closed or channel.exit_status_ready():
                        break
                    continue
                except Exception:
                    break
                if not data:
                    break
                try:
                    await websocket.send_bytes(data)
                except Exception:
                    break

        async def ws_to_ssh() -> None:
            while True:
                try:
                    message = await websocket.receive()
                except Exception:
                    break
                msg_type = message.get("type")
                if msg_type == "websocket.disconnect":
                    break
                if "bytes" in message and message["bytes"] is not None:
                    payload = message["bytes"]
                    try:
                        await loop.run_in_executor(None, channel.send, payload)
                    except Exception:
                        break
                    continue
                if "text" in message and message["text"] is not None:
                    text = message["text"]
                    # Simple control messages: JSON with {"type":"resize","cols":..,"rows":..}
                    if text.startswith("{"):
                        try:
                            import json

                            obj = json.loads(text)
                            if obj.get("type") == "resize":
                                cols = int(obj.get("cols", self.cols))
                                rows = int(obj.get("rows", self.rows))
                                await loop.run_in_executor(None, channel.resize_pty, cols, rows)
                                continue
                        except Exception:
                            pass
                    try:
                        await loop.run_in_executor(None, channel.send, text.encode("utf-8"))
                    except Exception:
                        break

        sender = asyncio.create_task(ssh_to_ws())
        receiver = asyncio.create_task(ws_to_ssh())
        done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            with contextlib.suppress(Exception):
                task.result()
        self.close()
        with contextlib.suppress(Exception):
            await websocket.close()
