"""Explicit mapping from Taiga DTOs to MCP response models."""

from __future__ import annotations

from typing import Any

from taiga_mcp.domain.models import Verbosity
from taiga_mcp.schemas.models import ItemResponse, ItemSummary, TaigaItemDTO

_WEB_SEGMENT = {
    "userstories": "us",
    "tasks": "task",
    "issues": "issue",
    "epics": "epic",
}


def map_item(
    raw: dict[str, Any],
    *,
    resource: str,
    web_base_url: str,
    verbosity: Verbosity = Verbosity.STANDARD,
) -> ItemSummary | ItemResponse:
    dto = TaigaItemDTO.model_validate(raw)
    subject = dto.subject or dto.name or dto.slug or f"{resource} {dto.id}"
    status_name = (dto.status_extra_info or {}).get("name")
    assignee = dto.assigned_to_extra_info or {}
    project_slug = (dto.project_extra_info or {}).get("slug")
    url = None
    if project_slug and dto.ref is not None and resource in _WEB_SEGMENT:
        url = (
            f"{web_base_url.rstrip('/')}/project/{project_slug}/{_WEB_SEGMENT[resource]}/{dto.ref}"
        )
    elif resource == "projects" and dto.slug:
        url = f"{web_base_url.rstrip('/')}/project/{dto.slug}"

    common = dict(
        id=dto.id,
        ref=dto.ref,
        project_id=dto.project,
        subject=subject,
        status_id=dto.status,
        status_name=status_name,
        assignee_id=dto.assigned_to,
        assignee_name=assignee.get("full_name_display") or assignee.get("username"),
        version=dto.version,
        is_blocked=dto.is_blocked,
        url=url,
    )
    if verbosity is Verbosity.MINIMAL:
        return ItemSummary(**common)

    known = set(TaigaItemDTO.model_fields)
    extra = {key: value for key, value in raw.items() if key not in known}
    assigned_users = raw.get("assigned_users") if resource == "userstories" else None
    story_points = raw.get("points") if resource == "userstories" else None
    return ItemResponse(
        **common,
        description=dto.description,
        milestone_id=dto.milestone,
        user_story_id=dto.user_story,
        tags=dto.tags or [],
        blocked_note=dto.blocked_note,
        created_at=dto.created_date,
        modified_at=dto.modified_date,
        assignee_ids=assigned_users if isinstance(assigned_users, list) else None,
        points_by_role=story_points if isinstance(story_points, dict) else None,
        extra=extra if verbosity is Verbosity.FULL else None,
    )
