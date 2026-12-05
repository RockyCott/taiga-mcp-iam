"""Reusable input types and validation constraints for MCP tools."""

from typing import Annotated

from pydantic import Field

PositiveInt = Annotated[int, Field(gt=0)]
PageSize = Annotated[int, Field(ge=1, le=100)]
NonEmpty = Annotated[str, Field(min_length=1)]
