"""RDP session backend built on FreeRDP.

A browser cannot speak the RDP protocol, so each session runs:

    Xvfb (virtual X display) -> xfreerdp3 (RDP client) -> x11vnc (VNC server)

The browser talks RFB/noVNC to the local x11vnc instance through the
authenticated HLRA WebSocket bridge. No external services are required.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import shutil
from collections.abc import AsyncIterator
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

_STARTUP_TIMEOUT = 10.0
_STOP_TIMEOUT = 5.0
_DISPLAY_SOCKET_DIR = Path("/tmp/.X11-unix")


class RdpError(Exception):
    """Raised when an RDP session cannot be started."""


class RdpSession:
    """Own the subprocesses for a single RDP session."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        width: int = 1280,
        height: int = 720,
        dpi: int = 96,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.width = width
        self.height = height
        self.dpi = dpi

        self.display: int | None = None
        self.vnc_port: int | None = None
        self._processes: list[asyncio.subprocess.Process] = []

    @staticmethod
    def backend_available() -> bool:
        return all(
            shutil.which(binary)
            for binary in (settings.rdp_freerdp_bin, settings.rdp_vnc_bin, settings.rdp_xvfb_bin)
        )

    @staticmethod
    @contextlib.asynccontextmanager
    async def _reserve_display() -> AsyncIterator[int]:
        for display in range(settings.rdp_display_min, settings.rdp_display_max + 1):
            lock = _DISPLAY_SOCKET_DIR / f"X{display}"
            pid_file = Path(f"/tmp/.X{display}-lock")
            if lock.exists() or pid_file.exists():
                continue
            yield display
            return
        raise RdpError("No free virtual display available")

    @staticmethod
    async def _reserve_port() -> int:
        for _ in range(20):
            server = await asyncio.start_server(
                lambda *_: None, host="127.0.0.1", port=0, limit=1
            )
            sockets = server.sockets or []
            if not sockets:
                server.close()
                continue
            port = int(sockets[0].getsockname()[1])
            server.close()
            await server.wait_closed()
            return port
        raise RdpError("No free local port available")

    @staticmethod
    async def _wait_for_port(port: int, proc: asyncio.subprocess.Process, label: str) -> None:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + _STARTUP_TIMEOUT
        while loop.time() < deadline:
            if proc.returncode is not None:
                raise RdpError(f"{label} exited during startup (code {proc.returncode})")
            try:
                _, writer = await asyncio.wait_for(
                    asyncio.open_connection("127.0.0.1", port), timeout=0.5
                )
                writer.close()
                await writer.wait_closed()
                return
            except (OSError, TimeoutError):
                await asyncio.sleep(0.1)
        raise RdpError(f"{label} did not become ready in time")

    async def start(self) -> int:
        """Start the virtual display and return the local VNC port."""
        if not self.backend_available():
            raise RdpError(
                "RDP backend is unavailable: install FreeRDP, Xvfb and x11vnc in the image"
            )

        async with self._reserve_display() as display:
            self.display = display
        self.vnc_port = await self._reserve_port()

        display_name = f":{self.display}"
        self._processes.append(
            await asyncio.create_subprocess_exec(
                settings.rdp_xvfb_bin,
                display_name,
                "-screen",
                "0",
                f"{self.width}x{self.height}x{settings.rdp_color_depth}",
                "-nolisten",
                "tcp",
                "-noreset",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        )
        x11vnc = await asyncio.create_subprocess_exec(
            settings.rdp_vnc_bin,
            "-display",
            display_name,
            "-rfbport",
            str(self.vnc_port),
            "-localhost",
            "-nopw",
            "-forever",
            "-noxdamage",
            "-shared",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        self._processes.append(x11vnc)

        await self._wait_for_port(self.vnc_port, x11vnc, "VNC server")

        freerdp_args = self._build_freerdp_args()
        try:
            proc = await asyncio.create_subprocess_exec(
                settings.rdp_freerdp_bin,
                "/args-from:stdin",
                env={**os.environ, "DISPLAY": display_name},
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except OSError as exc:
            raise RdpError(f"Failed to start FreeRDP: {exc}") from exc
        self._processes.append(proc)
        if proc.stdin is not None:
            proc.stdin.write(("\n".join(freerdp_args) + "\n").encode())
            await proc.stdin.drain()
            proc.stdin.close()

        await asyncio.sleep(0.5)
        if proc.returncode not in (None, 0):
            raise RdpError(f"FreeRDP exited during startup (code {proc.returncode})")

        logger.info(
            "RDP session started: target=%s:%s display=%s vnc_port=%s size=%sx%s",
            self.host,
            self.port,
            display_name,
            self.vnc_port,
            self.width,
            self.height,
        )
        return self.vnc_port

    def _build_freerdp_args(self) -> list[str]:
        """Build FreeRDP args; credentials are fed via stdin (never in argv)."""
        desktop_scale = max(100, min(250, round(self.dpi / 96 * 100)))
        return [
            f"/v:{self.host}",
            f"/port:{self.port}",
            f"/u:{self.username}",
            f"/p:{self.password}",
            f"/size:{self.width}x{self.height}",
            f"/bpp:{settings.rdp_color_depth}",
            f"/scale-desktop:{desktop_scale}",
            "/cert:ignore",
            "+compression",
            "+fonts",
            "-wallpaper",
            "-window-drag",
            "-menu-anims",
            "-themes",
        ]

    async def close(self) -> None:
        """Terminate session processes, newest first."""
        for proc in reversed(self._processes):
            if proc.returncode is not None:
                continue
            with contextlib.suppress(ProcessLookupError):
                proc.terminate()
        for proc in reversed(self._processes):
            if proc.returncode is not None:
                continue
            try:
                await asyncio.wait_for(proc.wait(), timeout=_STOP_TIMEOUT)
            except TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                with contextlib.suppress(Exception):
                    await proc.wait()
        self._processes.clear()

        if self.display is not None:
            with contextlib.suppress(OSError):
                (_DISPLAY_SOCKET_DIR / f"X{self.display}").unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                Path(f"/tmp/.X{self.display}-lock").unlink(missing_ok=True)
        logger.info("RDP session closed: target=%s:%s", self.host, self.port)
