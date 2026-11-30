"""ClassDash MCP server: an MCP Apps (SEP-1865) dashboard for student marks.

* ``show_class_dashboard`` is bound to the ``ui://classdash/dashboard.html``
  resource with ``_meta.ui.resourceUri``, so MCP Apps hosts such as the
  Google Antigravity App render an interactive dashboard **inline in chat**.
* ``open_class_dashboard_panel`` uses the same view but adds Antigravity's
  ``com.google.antigravity/ui`` entrypoints (``aux_pane`` side panel and
  ``global`` full-page view).
* ``get_subject_stats`` has ``visibility: ["app"]``: the dashboard calls it
  through ``tools/call`` when you change the subject or pass mark, but the
  agent does not see it in its tool list.
* Every tool also returns clear plain text, so text-only clients (Antigravity
  CLI/IDE, other MCP clients) still get a useful answer.
"""

from __future__ import annotations

import os
from importlib import resources
from pathlib import Path
from typing import Any

from mcp import types
from mcp.server.apps import Apps, ResourceCsp, client_supports_apps
from mcp.server.mcpserver import Context, MCPServer

from . import __version__
from .datasets import DatasetError, DatasetLibrary
from .stats import class_overview, overview_text, subject_stats, subject_text

UI_URI = "ui://classdash/dashboard.html"
ANTIGRAVITY_UI = "com.google.antigravity/ui"
DEFAULT_DATASET = "cse-sem5-sample"

INSTRUCTIONS = """ClassDash shows student marks as an interactive dashboard.
Call list_datasets first, then show_class_dashboard to display a class.
Use student_report for one student. Marks are read-only; nothing is modified."""


def dashboard_html() -> str:
    """The single-file HTML view (no external scripts, styles or fonts)."""
    return resources.files("classdash_mcp").joinpath("ui/dashboard.html").read_text(encoding="utf-8")


def _text(text: str) -> list[types.TextContent]:
    return [types.TextContent(type="text", text=text)]


def _error(msg: str) -> types.CallToolResult:
    return types.CallToolResult(content=_text(f"Error: {msg}"), is_error=True)


def build_server(data_dir: str | Path | None = None, include_bundled: bool = True) -> MCPServer:
    """Create the server. ``data_dir`` is an optional folder with your own CSV files."""
    if data_dir is None:
        data_dir = os.environ.get("CLASSDASH_DATA") or os.environ.get("PLUGIN_DATA") or None
    library = DatasetLibrary(data_dir, include_bundled=include_bundled)
    apps = Apps()
    ro = types.ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

    def dashboard_result(ctx: Context | None, dataset: str, subject: str | None, pass_mark: float) -> types.CallToolResult:
        try:
            ds = library.load(dataset)
            ov = class_overview(ds, pass_mark)
            chosen = subject or ds.subjects[0]
            st = subject_stats(ds, chosen, pass_mark)
        except DatasetError as exc:
            return _error(str(exc))
        text = overview_text(ov) + "\n\n" + subject_text(st)
        if ctx is not None and not client_supports_apps(ctx):
            text += "\n\n(Tip: open this in an MCP Apps host such as the Google Antigravity App to see the interactive dashboard.)"
        return types.CallToolResult(
            content=_text(text),
            structured_content={"overview": ov, "subject": st, "datasets": library.names()},
            _meta={"classdash/version": __version__},
        )

    @apps.tool(
        resource_uri=UI_URI,
        name="show_class_dashboard",
        title="Show class marks dashboard",
        description=(
            "Show an interactive dashboard for a class marks dataset: subject averages, pass rates, "
            "grade distribution, toppers and students below the pass mark. Renders inline in MCP Apps hosts."
        ),
        annotations=ro,
    )
    def show_class_dashboard(
        ctx: Context, dataset: str = DEFAULT_DATASET, subject: str | None = None, pass_mark: float = 40
    ) -> types.CallToolResult:
        return dashboard_result(ctx, dataset, subject, pass_mark)

    @apps.tool(
        resource_uri=UI_URI,
        name="open_class_dashboard_panel",
        title="Open class dashboard in side panel",
        description="Open the class marks dashboard in the Antigravity side panel (also available full page from Plugins).",
        annotations=ro,
        meta={ANTIGRAVITY_UI: {"entrypoints": [
            {"type": "aux_pane", "title": "ClassDash"},
            {"type": "global", "title": "ClassDash"},
        ]}},
    )
    def open_class_dashboard_panel(
        ctx: Context, dataset: str = DEFAULT_DATASET, subject: str | None = None, pass_mark: float = 40
    ) -> types.CallToolResult:
        return dashboard_result(ctx, dataset, subject, pass_mark)

    @apps.tool(
        resource_uri=UI_URI,
        visibility=["app"],
        name="get_subject_stats",
        title="Subject statistics (dashboard helper)",
        description="App-only helper the dashboard calls when you change the dataset, subject or pass mark.",
        annotations=ro,
    )
    def get_subject_stats(dataset: str = DEFAULT_DATASET, subject: str | None = None, pass_mark: float = 40) -> types.CallToolResult:
        return dashboard_result(None, dataset, subject, pass_mark)

    apps.add_html_resource(
        UI_URI,
        dashboard_html(),
        name="classdash-dashboard",
        title="ClassDash student marks dashboard",
        description="Interactive SVG charts and tables for a class marks dataset. Self-contained: no network access.",
        csp=ResourceCsp(),
        prefers_border=True,
    )

    mcp = MCPServer("classdash", title="ClassDash MCP App", version=__version__, instructions=INSTRUCTIONS, extensions=[apps])
    mcp.classdash = {"library": library, "apps": apps}  # type: ignore[attr-defined]

    @mcp.tool(annotations=ro)
    def list_datasets() -> dict[str, Any]:
        """List the class marks datasets you can open, with their subjects and student counts."""
        out = []
        for name in library.names():
            try:
                ds = library.load(name)
                out.append({"name": name, "students": len(ds.students), "subjects": ds.subjects})
            except DatasetError as exc:
                out.append({"name": name, "error": str(exc)})
        return {"datasets": out}

    @mcp.tool(annotations=ro)
    def student_report(roll: str, dataset: str = DEFAULT_DATASET, pass_mark: float = 40) -> types.CallToolResult:
        """Marks, grades, class rank and backlogs for one student (by roll number)."""
        try:
            ds = library.load(dataset)
            ov = class_overview(ds, pass_mark, top=len(ds.students))
        except DatasetError as exc:
            return _error(str(exc))
        student = next((s for s in ds.students if s.roll.casefold() == roll.strip().casefold()), None)
        if student is None:
            return _error(f"roll {roll!r} not found in {dataset}")
        rank = next(i for i, t in enumerate(ov["toppers"], 1) if t["roll"] == student.roll)
        rows = []
        for subject in ds.subjects:
            m = student.marks[subject]
            st = subject_stats(ds, subject, pass_mark, top=0)
            rows.append({"subject": subject, "mark": m, "class_mean": st["mean"],
                         "status": "absent" if m is None else ("pass" if m >= ov["pass_mark"] else "backlog")})
        mine = ov["toppers"][rank - 1]
        lines = [f"{student.name} ({student.roll}), {dataset}: {mine['percentage']}%, rank {rank} of {len(ds.students)}"]
        lines += [f"  - {r['subject']}: {'AB' if r['mark'] is None else format(r['mark'], 'g')} (class mean {r['class_mean']}) {r['status']}" for r in rows]
        return types.CallToolResult(
            content=_text("\n".join(lines)),
            structured_content={"roll": student.roll, "name": student.name, "percentage": mine["percentage"],
                                "rank": rank, "of": len(ds.students), "subjects": rows, "backlogs": mine["backlogs"]},
        )

    return mcp
