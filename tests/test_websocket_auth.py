from __future__ import annotations

import pytest
from fastapi import WebSocketException

from app.routers.terminal import WS_NOT_FOUND, WS_UNAUTHORIZED, _ws_int


class _FakeWebSocket:
    def __init__(self, params: dict[str, str] | None = None) -> None:
        self.query_params = params or {}
        self.cookies: dict[str, str] = {}


def test_ws_int_parses_and_validates_query_params():
    ws = _FakeWebSocket({"cols": "120", "rows": "32"})
    assert _ws_int(ws, "cols", 80, 20, 500) == 120  # type: ignore[arg-type]
    assert _ws_int(ws, "rows", 24, 5, 200) == 32  # type: ignore[arg-type]
    assert _ws_int(ws, "width", 1280, 320, 4096) == 1280  # type: ignore[arg-type]


@pytest.mark.parametrize("value", ["0", "-1", "abc", "9999"])
def test_ws_int_rejects_invalid_values(value: str):
    ws = _FakeWebSocket({"cols": value})
    with pytest.raises(WebSocketException) as exc:
        _ws_int(ws, "cols", 80, 20, 500)  # type: ignore[arg-type]
    assert exc.value.code == WS_NOT_FOUND


def test_ws_authentication_codes_are_explicit():
    assert WS_UNAUTHORIZED == 4401
    assert WS_NOT_FOUND == 4404
