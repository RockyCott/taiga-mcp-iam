"""Resolve project membership IDs and usernames from Taiga's two member representations."""

from __future__ import annotations

from typing import Any
from unicodedata import combining, normalize

from taiga_mcp.application.services import RequestSession


async def project_members(session: RequestSession, project_id: int) -> list[dict[str, Any]]:
    project = await session.taiga.get_json(f"/projects/{project_id}")
    directory = {
        member.get("id"): member
        for member in project.get("members") or []
        if isinstance(member, dict)
    }
    members: list[dict[str, Any]] = []
    page = 1
    while True:
        rows, _, has_next = await session.taiga.list_json(
            "/memberships", params={"project": project_id}, page=page, page_size=None
        )
        for row in rows:
            user_id = row.get("user")
            if type(user_id) is not int or user_id <= 0:
                user_id = None
            member = directory.get(user_id, {})
            username = member.get("username") or row.get("username") or row.get("user_name")
            name = (
                member.get("full_name") or row.get("full_name") or member.get("full_name_display")
            )
            members.append(
                {
                    "id": row["id"],
                    "user": user_id,
                    "user_id": user_id,
                    "project_id": project_id,
                    "subject": name or username or f"Membership {row['id']}",
                    "username": username,
                    "full_name": name,
                    "role_id": row.get("role"),
                    "role_name": row.get("role_name") or member.get("role_name"),
                    "is_active": row.get("is_user_active", member.get("is_active")),
                }
            )
        if not has_next or not rows:
            return members
        page += 1


def normalize_member_query(value: str) -> str:
    text = normalize("NFKD", value.casefold())
    without_accents = "".join(character for character in text if not combining(character))
    return " ".join(without_accents.split()).removeprefix("@").strip()
