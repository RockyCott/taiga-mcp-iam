"""FastMCP prompts generated from the shared catalog."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from fastmcp import FastMCP

from taiga_mcp.application.prompt_registry import prompt_registry
from taiga_mcp.config.settings import Settings

Language = Literal["en", "es"]


def register_prompts(mcp: FastMCP, settings: Settings) -> None:
    """Register prompts from a single source of metadata and templates."""

    def make_prompt(identifier: str) -> Callable[..., str]:
        def agile_prompt(
            source: str,
            language: Language | None = None,
            project_language: str | None = None,
        ) -> str:
            """Render instructions for an Agile artifact."""

            return prompt_registry.render(
                identifier,
                source,
                language=language or settings.default_language,
                project_language=project_language,
            )

        agile_prompt.__name__ = identifier
        return agile_prompt

    for identifier in sorted(prompt_registry.names()):
        definition = prompt_registry.definition(identifier)
        mcp.prompt(
            name=identifier,
            description=definition.description,
            tags={"agile", definition.category.casefold().replace(" ", "_")},
        )(make_prompt(identifier))


def prompt_names() -> set[str]:
    return prompt_registry.names()
