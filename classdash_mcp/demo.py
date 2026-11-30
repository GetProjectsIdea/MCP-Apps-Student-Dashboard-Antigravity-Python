"""Print what an MCP client sees: tool metadata, the ui:// resource and text output."""

from __future__ import annotations

import json

from mcp import Client

from .server import UI_URI, build_server

B, C, G, Y, D, R = "\033[1m", "\033[1;36m", "\033[1;32m", "\033[1;33m", "\033[2m", "\033[0m"


async def run_demo(dataset: str = "cse-sem5-sample", data_dir: str | None = None) -> int:
    server = build_server(data_dir)
    async with Client(server) as client:
        print(f"{B}ClassDash MCP App demo{R} {D}(text-only client, like Antigravity CLI){R}\n")
        print(f"{C}tools/list{R}")
        for t in (await client.list_tools()).tools:
            meta = t.meta or {}
            ui = meta.get("ui", {})
            extra = []
            if ui.get("resourceUri"):
                extra.append(f"ui → {ui['resourceUri']}")
            if ui.get("visibility"):
                extra.append(f"visibility {ui['visibility']}")
            if "com.google.antigravity/ui" in meta:
                kinds = [e["type"] for e in meta["com.google.antigravity/ui"]["entrypoints"]]
                extra.append(f"antigravity entrypoints {kinds}")
            print(f"  {G}{t.name:<28}{R} {D}{' · '.join(extra)}{R}")
        res = await client.read_resource(UI_URI)
        html = res.contents[0]
        print(f"\n{C}resources/read{R} {UI_URI}")
        print(f"  mimeType {Y}{html.mime_type}{R} · {len(html.text):,} bytes of self-contained HTML")
        print(f"\n{C}tools/call{R} show_class_dashboard {json.dumps({'dataset': dataset})}")
        result = await client.call_tool("show_class_dashboard", {"dataset": dataset})
        for block in result.content:
            for line in block.text.splitlines():
                print("  " + line)
        sc = result.structured_content or {}
        print(f"\n{D}structuredContent keys for the view: {sorted(sc)}{R}")
        return 1 if result.is_error else 0
