from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import WebSocket

from app.config import settings

logger = logging.getLogger(__name__)


def _encode_instruction(opcode: str, *args: str) -> str:
    parts = [opcode, *args]
    return ",".join(f"{len(p.encode('utf-8'))}.{p}" for p in parts) + ";"


async def _read_instruction(reader: asyncio.StreamReader) -> str | None:
    """Read a single Guacamole instruction terminated by ';'."""
    buf = bytearray()
    while True:
        chunk = await reader.read(1)
        if not chunk:
            return None if not buf else buf.decode("utf-8", errors="replace")
        buf += chunk
        if chunk == b";":
            return buf.decode("utf-8", errors="replace")


class GuacamoleBridge:
    """
    Minimal Guacamole protocol bridge between browser websocket and guacd.

    The browser speaks the Guacamole text protocol over websocket.
    This is enough to drive Guacamole.Client on the frontend for RDP/VNC.
    """

    def __init__(self, *, protocol: str, host: str, port: int, username: str, password: str,
                 width: int = 1280, height: int = 720, dpi: int = 96) -> None:
        self.protocol = protocol
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.width = width
        self.height = height
        self.dpi = dpi

    async def run(self, websocket: WebSocket) -> None:
        if not settings.guacd_host:
            await websocket.send_text(_encode_instruction("error", "guacd is not configured", "0"))
            await websocket.close()
            return

        logger.info(
            "Guacamole connect: protocol=%s target=%s:%s user=%s size=%sx%s dpi=%s",
            self.protocol,
            self.host,
            self.port,
            self.username,
            self.width,
            self.height,
            self.dpi,
        )

        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(settings.guacd_host, settings.guacd_port), timeout=10
            )
        except Exception as exc:
            logger.exception("guacd connection failed")
            await websocket.send_text(
                _encode_instruction("error", f"guacd connection failed: {exc}", "0")
            )
            await websocket.close()
            return

        try:
            await self._handshake(reader, writer)
        except Exception as exc:
            logger.exception("Guacamole handshake failed")
            with contextlib.suppress(Exception):
                await websocket.send_text(
                    _encode_instruction("error", f"Guacamole handshake failed: {exc}", "0")
                )
                await websocket.close()
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
            return

        async def guacd_to_ws() -> None:
            while True:
                try:
                    data = await reader.read(65536)
                except Exception:
                    break
                if not data:
                    break
                try:
                    # Guacamole protocol is text; forward as text.
                    await websocket.send_text(data.decode("utf-8", errors="replace"))
                except Exception:
                    break

        async def ws_to_guacd() -> None:
            while True:
                try:
                    message = await websocket.receive()
                except Exception:
                    break
                if message.get("type") == "websocket.disconnect":
                    break
                text = message.get("text")
                if text is None:
                    data = message.get("bytes")
                    if data is None:
                        continue
                    text = data.decode("utf-8", errors="replace")
                try:
                    writer.write(text.encode("utf-8"))
                    await writer.drain()
                except Exception:
                    break

        sender = asyncio.create_task(guacd_to_ws())
        receiver = asyncio.create_task(ws_to_guacd())
        done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            with contextlib.suppress(Exception):
                err = task.exception()
                if err:
                    logger.warning("Guacamole bridge task ended with error: %s", err)
        logger.info(
            "Guacamole session closed: protocol=%s target=%s:%s",
            self.protocol,
            self.host,
            self.port,
        )
        with contextlib.suppress(Exception):
            writer.close()
            await writer.wait_closed()
        with contextlib.suppress(Exception):
            await websocket.close()

    async def _handshake(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        # select
        writer.write(_encode_instruction("select", self.protocol).encode("utf-8"))
        await writer.drain()

        args_instr = await _read_instruction(reader)
        if not args_instr or not args_instr.startswith("4.args"):
            raise RuntimeError(f"unexpected guacd response: {args_instr!r}")

        # Parse arg names from args instruction: 4.args,Len.name,...
        arg_names = self._parse_args(args_instr)

        # Build values mapping for common args.
        values_map = {
            "hostname": self.host,
            "port": str(self.port),
            "username": self.username,
            "password": self.password,
            "ignore-cert": "true",
            "security": "any",
            "disable-auth": "",
            "color-depth": "16",
            "width": str(self.width),
            "height": str(self.height),
            "dpi": str(self.dpi),
        }
        values = [values_map.get(name, "") for name in arg_names]

        # size handshake
        writer.write(
            _encode_instruction(
                "size", str(self.width), str(self.height), str(self.dpi)
            ).encode("utf-8")
        )
        writer.write(_encode_instruction("audio").encode("utf-8"))
        writer.write(_encode_instruction("video").encode("utf-8"))
        writer.write(_encode_instruction("image", "image/png", "image/jpeg").encode("utf-8"))
        # connect
        writer.write(_encode_instruction("connect", *values).encode("utf-8"))
        await writer.drain()

    @staticmethod
    def _parse_args(instr: str) -> list[str]:
        # instr like: 4.args,8.hostname,4.port,...;
        # skip opcode (first element)
        body = instr.rstrip(";")
        parts = []
        i = 0
        n = len(body)
        while i < n:
            # read length
            dot = body.find(".", i)
            if dot == -1:
                break
            try:
                length = int(body[i:dot])
            except ValueError:
                break
            i = dot + 1
            parts.append(body[i : i + length])
            i = i + length
            if i < n and body[i] == ",":
                i += 1
        return parts[1:]  # drop "args"
