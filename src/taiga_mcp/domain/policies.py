"""Pure authorization and workflow policies."""

from __future__ import annotations

from taiga_mcp.domain.exceptions import InsufficientScope
from taiga_mcp.domain.models import ActorIdentity


def require_scope(actor: ActorIdentity, scope: str) -> None:
    """Require a scope without trusting any tool argument for authorization."""

    if scope not in actor.scopes:
        raise InsufficientScope(f"Se requiere el alcance OAuth: {scope}")


def looks_like_duplicate(subject: str, existing_subjects: list[str]) -> bool:
    """Detect exact normalized duplicates without speculative fuzzy matching."""

    normalized = " ".join(subject.casefold().split())
    return any(" ".join(item.casefold().split()) == normalized for item in existing_subjects)
