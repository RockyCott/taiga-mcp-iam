"""Shared MCP tool annotations."""

from typing import Any, Final

READ_ONLY: Final[dict[str, Any]] = {
    "readOnlyHint": True,
    "openWorldHint": True,
}

WRITE: Final[dict[str, Any]] = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "openWorldHint": True,
}
