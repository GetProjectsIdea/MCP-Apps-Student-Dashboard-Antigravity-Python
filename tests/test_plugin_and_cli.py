"""Antigravity plugin files, the stdio entry point and the CLI."""

import json
import re
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from classdash_mcp import __version__
from classdash_mcp.__main__ import main

ROOT = Path(__file__).resolve().parent.parent


def test_plugin_manifest():
    m = json.loads((ROOT / "plugin.json").read_text())
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", m["name"])
    assert m["version"] == __version__
    assert (ROOT / m["logo"]).is_file()
    assert len(m["suggestedPrompts"]) <= 3
    assert m["license"] == "MIT" and m["repository"].startswith("https://github.com/GetProjectsIdea/")
    assert 0 < len(m["description"]) <= 160
    for word in ("Antigravity", "Gemini", "Claude", "Cursor"):
        assert not m["displayName"].startswith(word)


def test_mcp_config_points_to_script():
    cfg = json.loads((ROOT / "mcp_config.json").read_text())
    server = cfg["mcpServers"]["classdash"]
    assert server["args"][0] == "${PLUGIN_ROOT}/scripts/run_server.py"
    assert (ROOT / "scripts" / "run_server.py").is_file()
    assert server["env"]["CLASSDASH_DATA"] == "${PLUGIN_DATA}"


async def test_real_stdio_server_round_trip():
    """Launch scripts/run_server.py exactly like Antigravity does and talk MCP over stdio."""
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "scripts" / "run_server.py")])
    async with Client(params) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        res = await c.call_tool("show_class_dashboard", {"dataset": "mca-sem2-sample"})
        html = await c.read_resource("ui://classdash/dashboard.html")
    assert "show_class_dashboard" in names
    assert res.structured_content["overview"]["students"] == 30
    assert html.contents[0].mime_type == "text/html;profile=mcp-app"


def test_cli_demo(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "ui → ui://classdash/dashboard.html" in out
    assert "visibility ['app']" in out and "antigravity entrypoints ['aux_pane', 'global']" in out
    assert "text/html;profile=mcp-app" in out and "Class dashboard: cse-sem5-sample" in out


def test_cli_demo_bad_dataset(capsys):
    assert main(["demo", "--dataset", "missing"]) == 1


def test_cli_version(capsys):
    try:
        main(["--version"])
    except SystemExit as e:
        assert e.code == 0
    assert __version__ in capsys.readouterr().out
