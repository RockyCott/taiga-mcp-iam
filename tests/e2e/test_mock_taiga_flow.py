from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import httpx
import pytest
import respx

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.domain.models import ActorIdentity
from taiga_mcp.infrastructure.persistence.database import Database
from taiga_mcp.infrastructure.persistence.repositories import Repository
from taiga_mcp.schemas.models import EpicWorkflowInput, StoryDraft, StoryWorkflowInput, TaskDraft


@pytest.mark.e2e
async def test_link_read_preview_approve_and_execute(
    services: ApplicationServices, database: Database
) -> None:
    actor = ActorIdentity(
        "alice-subject",
        "https://id.example/realms/team",
        email="alice@example.test",
        scopes=frozenset({"taiga:read", "taiga:write"}),
    )
    linking = await services.create_linking_url(actor)
    challenge = parse_qs(urlparse(linking["linking_url"]).query)["challenge"][0]

    with respx.mock:
        respx.get("https://taiga.example/api/v1/users/me").mock(
            return_value=httpx.Response(200, json={"id": 11, "username": "alice-taiga"})
        )
        linked = await services.validate_and_link_application_token(challenge, "alice-app-token")
    assert linked == {"connected": True, "taiga_username": "alice-taiga"}

    project = {
        "id": 3,
        "name": "Alpha",
        "slug": "alpha",
        "project_extra_info": {"slug": "alpha"},
    }
    with respx.mock:
        list_route = respx.get("https://taiga.example/api/v1/projects").mock(
            return_value=httpx.Response(200, json=[project], headers={"x-pagination-count": "1"})
        )
        project_route = respx.get("https://taiga.example/api/v1/projects/3").mock(
            return_value=httpx.Response(200, json=project)
        )
        async with database.session() as db_session:
            repo = Repository(db_session, services.cipher)
            session = await services.open_session(actor, repo, "e2e-read")
            page = await services.list_items(session, "projects")
            preview = await services.preview_workflow(
                session,
                "create_user_story_with_tasks",
                StoryWorkflowInput(
                    project_id=3,
                    subject="Authenticate team members",
                    acceptance_criteria=[
                        "Given valid SSO, when signing in, then access is granted"
                    ],
                    tasks=[TaskDraft(subject="Implement OIDC callback")],
                ),
                dry_run=False,
            )
        assert list_route.called and project_route.called
    assert page.total == 1
    assert preview.plan_id and preview.approval_url

    approval_token = parse_qs(urlparse(preview.approval_url).query)["token"][0]
    await services.approve_workflow(__import__("uuid").UUID(preview.plan_id), approval_token)

    with respx.mock:
        story_route = respx.post("https://taiga.example/api/v1/userstories").mock(
            return_value=httpx.Response(201, json={"id": 100, "ref": 7})
        )
        task_route = respx.post("https://taiga.example/api/v1/tasks").mock(
            return_value=httpx.Response(201, json={"id": 200, "ref": 8})
        )
        async with database.session() as db_session:
            repo = Repository(db_session, services.cipher)
            session = await services.open_session(actor, repo, "e2e-write")
            result = await services.execute_workflow(
                session, __import__("uuid").UUID(preview.plan_id)
            )
        assert story_route.calls[0].request.headers["authorization"] == (
            "Application alice-app-token"
        )
        assert task_route.called

    assert result.status == "succeeded"
    assert [item["type"] for item in result.created_resources] == ["user_story", "task"]


@pytest.mark.e2e
@pytest.mark.parametrize("association_status", [201, 404])
async def test_epic_workflow_accounts_for_the_nested_relation(
    services: ApplicationServices, database: Database, association_status: int
) -> None:
    actor = ActorIdentity(
        "epic-writer",
        "https://id.example/realms/team",
        scopes=frozenset({"taiga:read", "taiga:write"}),
    )
    link = await services.create_linking_url(actor)
    challenge = parse_qs(urlparse(link["linking_url"]).query)["challenge"][0]
    base = "https://taiga.example/api/v1"
    with respx.mock:
        respx.get(f"{base}/users/me").respond(json={"id": 12, "username": "epic-writer"})
        await services.validate_and_link_application_token(challenge, "synthetic-token")
    with respx.mock:
        respx.get(f"{base}/projects/3").respond(json={"id": 3, "name": "Sandbox"})
        async with database.session() as db:
            session = await services.open_session(actor, Repository(db, services.cipher))
            preview = await services.preview_workflow(
                session,
                "create_epic_with_user_stories",
                EpicWorkflowInput(
                    project_id=3, title="Epic", stories=[StoryDraft(subject="Story")]
                ),
                dry_run=False,
            )
    assert preview.plan_id and preview.approval_url
    plan_id = UUID(preview.plan_id)
    approval = parse_qs(urlparse(preview.approval_url).query)["token"][0]
    await services.approve_workflow(plan_id, approval)
    with respx.mock:
        respx.post(f"{base}/epics").respond(201, json={"id": 25, "ref": 9})
        respx.post(f"{base}/userstories").respond(201, json={"id": 99, "ref": 35})
        relationship = respx.post(f"{base}/epics/25/related_userstories").respond(
            association_status, json={"epic": 25, "user_story": 99, "order": 1}
        )
        async with database.session() as db:
            session = await services.open_session(actor, Repository(db, services.cipher))
            result = await services.execute_workflow(session, plan_id)
    assert json.loads(relationship.calls.last.request.content) == {"epic": 25, "user_story": 99}
    assert [item["id"] for item in result.created_resources] == [25, 99]
    assert result.status == ("succeeded" if association_status == 201 else "partial")
    if association_status == 404:
        assert result.errors[0]["operation"] == "link_user_story_to_epic"
        assert result.errors[0]["user_story_id"] == 99
