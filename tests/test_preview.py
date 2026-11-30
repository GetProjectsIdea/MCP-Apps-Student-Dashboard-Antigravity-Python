"""The local preview host proxies MCP like a real MCP Apps host would."""

import json
import urllib.error
import urllib.request

import pytest

from classdash_mcp.preview import start_preview


@pytest.fixture(scope="module")
def base():
    httpd, bridge = start_preview(0)
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    bridge.close()


def get(url):
    with urllib.request.urlopen(url, timeout=20) as r:
        return r.status, r.headers.get("Content-Type"), r.read()


def post(url, body: bytes):
    req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def call(base, name, arguments, caller):
    return post(base + "/api/call", json.dumps({"name": name, "arguments": arguments, "caller": caller}).encode())


def test_host_page(base):
    status, ctype, body = get(base + "/")
    assert status == 200 and ctype.startswith("text/html")
    assert b'sandbox="allow-scripts"' in body and b"ui/initialize" in body
    assert b"__VERSION__" not in body


def test_tools_include_meta(base):
    _, _, body = get(base + "/api/tools")
    tools = {t["name"]: t for t in json.loads(body)["tools"]}
    assert tools["show_class_dashboard"]["_meta"]["ui"]["resourceUri"] == "ui://classdash/dashboard.html"


def test_resource_read(base):
    _, _, body = get(base + "/api/resource?uri=ui://classdash/dashboard.html")
    content = json.loads(body)["contents"][0]
    assert content["mimeType"] == "text/html;profile=mcp-app" and "ClassDash" in content["text"]


def test_only_ui_resources_are_served(base):
    with pytest.raises(urllib.error.HTTPError) as e:
        get(base + "/api/resource?uri=file:///etc/passwd")
    assert e.value.code == 403


def test_agent_call_returns_camel_case_result(base):
    status, res = call(base, "show_class_dashboard", {"dataset": "mca-sem2-sample"}, "agent")
    assert status == 200 and res["structuredContent"]["overview"]["students"] == 30
    assert res["content"][0]["type"] == "text"


def test_visibility_is_enforced(base):
    status, res = call(base, "get_subject_stats", {}, "agent")
    assert status == 403 and "not callable by the agent" in res["error"]
    status, res = call(base, "get_subject_stats", {"subject": "DBMS"}, "app")
    assert status == 200 and res["structuredContent"]["subject"]["subject"] == "DBMS"


def test_unknown_tool_and_bad_bodies(base):
    assert call(base, "rm_rf", {}, "app")[0] == 403
    assert post(base + "/api/call", b"not json")[0] == 400
    assert post(base + "/api/call", json.dumps({"name": "list_datasets", "arguments": [1]}).encode())[0] == 400
    assert post(base + "/api/call", b"x" * 70_000)[0] == 413
    assert post(base + "/api/nope", b"{}")[0] == 404


def test_tool_errors_pass_through(base):
    status, res = call(base, "show_class_dashboard", {"dataset": "../x"}, "agent")
    assert status == 200 and res["isError"] is True
