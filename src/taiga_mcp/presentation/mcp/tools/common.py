"""Shared tool annotations and argument types."""

from typing import Annotated

from mcp.types import ToolAnnotations
from pydantic import Field

PositiveInt = Annotated[int, Field(gt=0)]
PageSize = Annotated[int, Field(ge=1, le=100)]
NonEmpty = Annotated[str, Field(min_length=1)]

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True)
