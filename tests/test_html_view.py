"""Static checks on the single-file MCP App view."""

import re

import pytest

from classdash_mcp.server import dashboard_html


@pytest.fixture(scope="module")
def html():
    return dashboard_html()


def test_speaks_the_sep_1865_handshake(html):
    for needle in ['"ui/initialize"', "appCapabilities", "appInfo", 'PROTOCOL_VERSION = "2026-01-26"',
                   '"ui/notifications/initialized"', '"ui/notifications/tool-result"', '"ui/notifications/tool-input"',
                   '"ui/notifications/size-changed"', '"ui/notifications/host-context-changed"']:
        assert needle in html, needle


def test_calls_app_only_tool_and_host_actions(html):
    assert '"tools/call", { name: "get_subject_stats"' in html
    assert '"ui/message"' in html and '"ui/update-model-context"' in html


def test_answers_host_requests(html):
    assert 'msg.method === "ping"' in html and "-32601" in html


def test_only_trusts_parent_frame(html):
    assert "event.source !== window.parent" in html


def test_no_external_resources(html):
    urls = set(re.findall(r"https?://[^\s\"'<>)]+", html))
    assert urls <= {"http://www.w3.org/2000/svg"}, urls
    assert "<script src" not in html and "<link" not in html and "@import" not in html
    assert "fetch(" not in html and "XMLHttpRequest" not in html


def test_never_injects_html_from_data(html):
    assert "innerHTML" not in html and "insertAdjacentHTML" not in html and "eval(" not in html


def test_uses_host_theme_variables(html):
    assert "var(--color-background-primary" in html and "var(--color-text-primary" in html
    assert 'data-theme="dark"' in html


def test_size_under_antigravity_limit(html):
    assert len(html.encode()) < 10 * 1024 * 1024
