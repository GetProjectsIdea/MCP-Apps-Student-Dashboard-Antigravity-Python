import json

import pytest

from classdash_mcp import __version__
from classdash_mcp.server import ANTIGRAVITY_UI, UI_URI, build_server
from conftest import SMALL_CSV, apps_client, sc, text_of

UI_TOOLS = {"show_class_dashboard", "open_class_dashboard_panel", "get_subject_stats"}


async def test_tools_carry_mcp_apps_metadata(server, mode):
    async with apps_client(server, mode) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert set(tools) == UI_TOOLS | {"list_datasets", "student_report"}
    for name in UI_TOOLS:
        assert tools[name].meta["ui"]["resourceUri"] == UI_URI
    assert "ui" not in (tools["list_datasets"].meta or {})
    assert tools["get_subject_stats"].meta["ui"]["visibility"] == ["app"]
    assert "visibility" not in tools["show_class_dashboard"].meta["ui"]  # default: model + app


async def test_antigravity_entrypoints_only_on_panel_tool(server, mode):
    async with apps_client(server, mode) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    entry = tools["open_class_dashboard_panel"].meta[ANTIGRAVITY_UI]["entrypoints"]
    assert [e["type"] for e in entry] == ["aux_pane", "global"]
    # the inline tool must NOT declare aux_pane/global, or Antigravity would not render it inline
    assert ANTIGRAVITY_UI not in tools["show_class_dashboard"].meta


async def test_ui_resource_is_mcp_app_html(server, mode):
    async with apps_client(server, mode) as c:
        res = await c.read_resource(UI_URI)
        listed = {r.uri: r for r in (await c.list_resources()).resources}
    content = res.contents[0]
    assert content.mime_type == "text/html;profile=mcp-app"
    assert content.text.lstrip().lower().startswith("<!doctype html>")
    assert UI_URI in listed
    meta = listed[UI_URI].meta or {}
    assert meta["ui"]["prefersBorder"] is True
    assert meta["ui"]["csp"] == {}  # default-deny: no external domains requested


async def test_dashboard_returns_text_and_structured_content(server, mode):
    async with apps_client(server, mode) as c:
        res = await c.call_tool("show_class_dashboard", {"dataset": "cse-sem5-sample"})
    assert not res.is_error
    data = sc(res)
    assert set(data) == {"overview", "subject", "datasets"}
    assert data["overview"]["students"] == 48
    assert data["subject"]["subject"] == data["overview"]["subjects"][0]
    assert "Class dashboard: cse-sem5-sample (48 students" in text_of(res)
    assert "Tip:" not in text_of(res)  # the client renders the UI, no hint needed
    assert res.meta["classdash/version"] == __version__


async def test_text_only_client_gets_a_hint(server, mode):
    async with apps_client(server, mode, apps=False) as c:
        res = await c.call_tool("show_class_dashboard", {})
    assert "Google Antigravity App" in text_of(res)
    assert sc(res)["overview"]["dataset"] == "cse-sem5-sample"


async def test_manual_launch_with_empty_arguments(server, mode):
    """Antigravity passes {} when you open the panel or full page from the Plugins menu."""
    async with apps_client(server, mode) as c:
        res = await c.call_tool("open_class_dashboard_panel", {})
    assert not res.is_error and sc(res)["overview"]["dataset"] == "cse-sem5-sample"


async def test_app_only_helper_changes_subject_and_pass_mark(server, mode):
    async with apps_client(server, mode) as c:
        res = await c.call_tool("get_subject_stats", {"dataset": "mca-sem2-sample", "subject": "Data Structures", "pass_mark": 50})
    st = sc(res)["subject"]
    assert st["subject"] == "Data Structures" and st["pass_mark"] == 50
    assert sc(res)["overview"]["dataset"] == "mca-sem2-sample"


@pytest.mark.parametrize(
    "args, msg",
    [
        ({"dataset": "../../etc/passwd"}, "invalid dataset name"),
        ({"dataset": "missing"}, "not found"),
        ({"subject": "Chemistry"}, "unknown subject"),
        ({"pass_mark": 150}, "pass_mark"),
    ],
)
async def test_bad_input_returns_tool_error(server, args, msg):
    async with apps_client(server) as c:
        res = await c.call_tool("show_class_dashboard", args)
    assert res.is_error and msg in text_of(res)


async def test_list_datasets(server):
    async with apps_client(server) as c:
        res = await c.call_tool("list_datasets", {})
    data = sc(res)
    names = {d["name"]: d for d in data["datasets"]}
    assert names["mca-sem2-sample"]["students"] == 30
    assert "Machine Learning" in names["cse-sem5-sample"]["subjects"]


async def test_student_report(tmp_path):
    (tmp_path / "small.csv").write_text(SMALL_CSV)
    srv = build_server(tmp_path)
    async with apps_client(srv) as c:
        res = await c.call_tool("student_report", {"roll": "r2", "dataset": "small"})
        missing = await c.call_tool("student_report", {"roll": "R9", "dataset": "small"})
    data = sc(res)
    assert data["name"] == "Bala" and data["rank"] == 4 and data["of"] == 4
    assert data["backlogs"] == ["Maths"]
    assert [r["status"] for r in data["subjects"]] == ["backlog", "absent"]
    assert "Physics: AB" in text_of(res)
    assert missing.is_error and "not found" in text_of(missing)


async def test_data_dir_from_environment(tmp_path, monkeypatch):
    (tmp_path / "env-class.csv").write_text(SMALL_CSV)
    monkeypatch.setenv("CLASSDASH_DATA", str(tmp_path))
    srv = build_server()
    async with apps_client(srv) as c:
        res = await c.call_tool("show_class_dashboard", {"dataset": "env-class"})
    assert sc(res)["overview"]["students"] == 4
    assert "env-class" in sc(res)["datasets"]


def test_structured_content_is_json_and_small():
    """Antigravity persists tool results up to 1 MiB; keep the payload far below that."""
    import asyncio

    async def go():
        async with apps_client(build_server()) as c:
            return await c.call_tool("show_class_dashboard", {})

    res = asyncio.run(go())
    assert len(json.dumps(res.structured_content)) < 50_000
