"""Olive-advisory MCP server (Skills over MCP, SEP-2640 pilot).

Scaffold only (STEP 2). Tools arrive in STEP 4, the skills extension in STEP 6.
Spec facts: see docs/spec-notes.md.
"""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer

ROOT: Path = Path(__file__).resolve().parent
DATA_DIR: Path = ROOT / "data"
SKILLS_DIR: Path = ROOT / "skills"
SERVER_NAME: str = "olive-advisory"

mcp = MCPServer(SERVER_NAME)


def main() -> None:
    """Run the server over stdio."""
    mcp.run("stdio")


if __name__ == "__main__":
    main()
