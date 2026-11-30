from __future__ import annotations

from typing import Any

import pytest
from mcp import Client
from mcp.client.extension import advertise
from mcp.server.apps import APP_MIME_TYPE, EXTENSION_ID

from classdash_mcp.server import build_server

SMALL_CSV = """roll,name,Maths,Physics
R1,Asha,95,40
R2,Bala,35,AB
R3,Chitra,60,72
R4,Dev,40,39
"""


@pytest.fixture
def server():
    return build_server(None)


@pytest.fixture(params=["legacy", "auto"], ids=["initialize-handshake", "modern-discover"])
def mode(request):
    return request.param


def apps_client(server, mode: str = "auto", apps: bool = True) -> Client:
    """A client that advertises MCP Apps support (like the Antigravity App) or not (like the CLI)."""
    ext = [advertise(EXTENSION_ID, {"mimeTypes": [APP_MIME_TYPE]})] if apps else None
    return Client(server, mode=mode, extensions=ext)


def text_of(result) -> str:
    return "\n".join(getattr(b, "text", "") for b in result.content)


def sc(result) -> dict[str, Any]:
    return result.structured_content or {}
