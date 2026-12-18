from __future__ import annotations

from fastapi import Request


def wants_json(request: Request) -> bool:
    """Return True when the client prefers a JSON response over an HTML redirect."""
    return "application/json" in request.headers.get("accept", "")
