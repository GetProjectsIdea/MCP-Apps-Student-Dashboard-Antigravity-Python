"""Command line entry point.

    classdash-mcp serve              # stdio MCP server (what Antigravity launches)
    classdash-mcp serve --transport streamable-http --port 8000
    classdash-mcp preview            # local MCP Apps test host in your browser
    classdash-mcp demo               # what a text-only MCP client sees
"""

from __future__ import annotations

import argparse
import sys

from . import __version__


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="classdash-mcp", description="ClassDash: MCP Apps student marks dashboard")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("serve", help="run the MCP server (default)")
    s.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--data-dir", default=None, help="folder with your own marks CSV files")
    p = sub.add_parser("preview", help="open the dashboard in a local MCP Apps test host")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--data-dir", default=None)
    p.add_argument("--no-browser", action="store_true")
    d = sub.add_parser("demo", help="print the tool list and text output (text-only client view)")
    d.add_argument("--dataset", default="cse-sem5-sample")
    d.add_argument("--data-dir", default=None)
    args = ap.parse_args(argv)

    if args.cmd in (None, "serve"):
        from .server import build_server

        server = build_server(getattr(args, "data_dir", None))
        if getattr(args, "transport", "stdio") == "stdio":
            server.run("stdio")
        else:
            server.run("streamable-http", host=args.host, port=args.port)
        return 0
    if args.cmd == "preview":
        from .preview import serve_preview

        serve_preview(port=args.port, data_dir=args.data_dir, open_browser=not args.no_browser)
        return 0
    if args.cmd == "demo":
        import asyncio

        from .demo import run_demo

        return asyncio.run(run_demo(args.dataset, args.data_dir))
    return 1


if __name__ == "__main__":
    sys.exit(main())
