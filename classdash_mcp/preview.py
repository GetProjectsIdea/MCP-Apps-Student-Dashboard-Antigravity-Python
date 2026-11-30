"""A tiny local MCP Apps *test host* for the ClassDash view.

Antigravity renders the ``ui://`` view inside its own sandboxed iframe. To test
the same view without Antigravity, ``classdash-mcp preview`` starts this host:

* the browser page embeds the view in ``<iframe sandbox="allow-scripts">``
  (opaque origin, no same-origin access) and speaks the SEP-1865 JSON-RPC
  protocol with it over ``postMessage``;
* this Python process holds a real MCP ``Client`` session to the ClassDash
  server and proxies ``tools/call`` / ``resources/read`` for the page;
* like a real host it enforces ``_meta.ui.visibility``: the view may only call
  tools whose visibility includes ``"app"``.

It binds to 127.0.0.1 only and is meant for development, not production.
"""

from __future__ import annotations

import asyncio
import json
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from mcp import Client
from mcp.client.extension import advertise
from mcp.server.apps import APP_MIME_TYPE, EXTENSION_ID

from . import __version__
from .server import build_server

MAX_BODY = 64_000


class Bridge:
    """Runs an MCP client session on a background event loop."""

    def __init__(self, data_dir: str | Path | None = None) -> None:
        self.server = build_server(data_dir)
        self.loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self.thread = threading.Thread(target=self._thread_main, daemon=True)
        self.thread.start()
        if not self._ready.wait(30) or self._error:
            raise RuntimeError(f"could not start the MCP client session: {self._error}")

    def _thread_main(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._session())

    async def _session(self) -> None:
        """Keep one client session open (entered and exited in the same task)."""
        self._stop = asyncio.Event()
        try:
            async with Client(self.server, extensions=[advertise(EXTENSION_ID, {"mimeTypes": [APP_MIME_TYPE]})]) as client:
                self.client = client
                self.tools = {t.name: t for t in (await client.list_tools()).tools}
                self._ready.set()
                await self._stop.wait()
        except BaseException as exc:  # noqa: BLE001
            self._error = exc
            self._ready.set()

    def _run(self, coro: Any) -> Any:
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout=30)

    def visibility(self, name: str) -> list[str]:
        tool = self.tools.get(name)
        if tool is None:
            raise KeyError(name)
        ui = (tool.meta or {}).get("ui") or {}
        return list(ui.get("visibility") or ["model", "app"])

    def tool_list(self) -> list[dict[str, Any]]:
        return [t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in self.tools.values()]

    def call(self, name: str, arguments: dict[str, Any], caller: str) -> dict[str, Any]:
        """Call a tool as the ``agent`` or as the ``app`` view, enforcing visibility."""
        try:
            vis = self.visibility(name)
        except KeyError:
            raise PermissionError(f"unknown tool {name!r}") from None
        needed = "app" if caller == "app" else "model"
        if needed not in vis:
            raise PermissionError(f"tool {name!r} is not callable by the {caller} (visibility {vis})")
        result = self._run(self.client.call_tool(name, arguments))
        return result.model_dump(by_alias=True, exclude_none=True, mode="json")

    def read(self, uri: str) -> dict[str, Any]:
        if not uri.startswith("ui://"):
            raise PermissionError("the preview host only serves ui:// resources")
        result = self._run(self.client.read_resource(uri))
        return result.model_dump(by_alias=True, exclude_none=True, mode="json")

    def close(self) -> None:
        if self.thread.is_alive():
            self.loop.call_soon_threadsafe(self._stop.set)
            self.thread.join(10)


def host_page() -> str:
    return resources.files("classdash_mcp").joinpath("ui/preview_host.html").read_text(encoding="utf-8")


def make_handler(bridge: Bridge) -> type[BaseHTTPRequestHandler]:
    page = host_page().replace("__VERSION__", __version__)

    class Handler(BaseHTTPRequestHandler):
        server_version = "ClassDashPreview/" + __version__

        def log_message(self, fmt: str, *args: Any) -> None:  # keep the terminal quiet
            pass

        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, obj: Any) -> None:
            self._send(status, json.dumps(obj).encode(), "application/json")

        def do_GET(self) -> None:
            url = urlparse(self.path)
            if url.path == "/":
                self._send(200, page.encode(), "text/html; charset=utf-8")
            elif url.path == "/favicon.ico":
                self._send(HTTPStatus.NO_CONTENT, b"", "image/x-icon")
            elif url.path == "/api/tools":
                self._json(200, {"tools": bridge.tool_list()})
            elif url.path == "/api/resource":
                uri = parse_qs(url.query).get("uri", [""])[0]
                try:
                    self._json(200, bridge.read(uri))
                except PermissionError as exc:
                    self._json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                except Exception as exc:  # noqa: BLE001 - surface MCP errors to the page
                    self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            if urlparse(self.path).path != "/api/call":
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large"})
                return
            try:
                req = json.loads(self.rfile.read(length) or b"{}")
                caller = "app" if req.get("caller") == "app" else "agent"
                args = req.get("arguments") or {}
                if not isinstance(args, dict):
                    raise ValueError("arguments must be an object")
                self._json(200, bridge.call(str(req.get("name", "")), args, caller))
            except PermissionError as exc:
                self._json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    return Handler


def start_preview(port: int = 8765, data_dir: str | Path | None = None) -> tuple[ThreadingHTTPServer, Bridge]:
    """Start the preview host in a background thread (used by tests and ``serve_preview``)."""
    bridge = Bridge(data_dir)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(bridge))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, bridge


def serve_preview(port: int = 8765, data_dir: str | Path | None = None, open_browser: bool = True) -> None:
    httpd, bridge = start_preview(port, data_dir)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"ClassDash MCP Apps preview host running at {url}  (Ctrl+C to stop)")
    print("Try: ?dataset=mca-sem2-sample&subject=Data%20Structures&theme=dark")
    if open_browser:
        webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.shutdown()
        bridge.close()
