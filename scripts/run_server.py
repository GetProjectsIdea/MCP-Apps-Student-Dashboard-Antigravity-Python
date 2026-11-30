#!/usr/bin/env python3
"""Start the ClassDash MCP server over stdio from a plugin folder.

Antigravity runs this through ``mcp_config.json``. It works from an installed
(read-only) plugin directory because it only adds the plugin root to
``sys.path``; the one dependency is the official MCP SDK (``pip install "mcp>=2.3,<3"``).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from classdash_mcp.__main__ import main
except ImportError as exc:  # pragma: no cover - depends on the user's Python
    sys.stderr.write(f"ClassDash needs the MCP Python SDK: pip install \"mcp>=2.3,<3\"  ({exc})\n")
    sys.exit(1)

if __name__ == "__main__":
    sys.exit(main(["serve", *sys.argv[1:]]))
