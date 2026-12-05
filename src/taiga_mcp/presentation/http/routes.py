"""Protected browser flows and non-sensitive operational endpoints."""

from __future__ import annotations

import hmac
from typing import Annotated, Any
from urllib.parse import urlencode
from uuid import UUID

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Cookie, Depends, Form, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastmcp.server.auth import AuthProvider

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.domain.exceptions import TaigaMCPError
from taiga_mcp.domain.models import ActorIdentity
from taiga_mcp.infrastructure.persistence.repositories import Repository, is_expired
from taiga_mcp.infrastructure.security.crypto import opaque_token, token_hash
from taiga_mcp.presentation.http.web.rendering import error_page, render


def _describe_workflow_step(step: dict[str, Any]) -> str:
    """Summarize a structured step for human approval."""

    operation = str(step.get("operation", ""))
    labels = {
        "create_epic": "Create the epic",
        "create_user_story": "Create the user story",
        "create_user_story_and_link": "Create and link the user story",
        "create_task": "Create the task",
        "create_issue": "Create the issue",
        "assign_story_to_sprint": "Assign the story to the sprint",
    }
    label = labels.get(operation, operation)
    if step.get("subject"):
        return f"{label}: {step['subject']}"
    if operation == "assign_story_to_sprint":
        return f"{label}: story {step.get('user_story_id')} → sprint {step.get('sprint_id')}"
    return label


def _workflow_label(name: str) -> str:
    return {
        "create_epic_with_user_stories": "Create an epic with user stories",
        "create_user_story_with_tasks": "Create a user story with tasks",
        "create_bug_with_reproduction_steps": "Create an issue with reproduction steps",
        "plan_sprint_from_backlog": "Plan a sprint from the backlog",
    }.get(name, name)


def create_router(services: ApplicationServices, auth: AuthProvider | None) -> APIRouter:
    settings = services.settings

    link_cookie_path = settings.public_path("/account/link")

    def approval_cookie_path(plan_id: UUID) -> str:
        return settings.public_path(f"/workflows/{plan_id}/approve")

    router = APIRouter()
    expected_revision = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    secure_cookie = (
        services.settings.environment == "production"
        or services.settings.public_base_url.scheme == "https"
    )

    async def verified_actor(
        authorization: Annotated[str | None, Header()] = None,
    ) -> ActorIdentity:
        if not services.settings.auth_required:
            return ActorIdentity(
                provider_subject="local-development",
                provider_issuer="urn:taiga-mcp:local",
                scopes=frozenset({"taiga:read", "taiga:write"}),
            )
        if auth is None or not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Bearer authentication is required")
        access = await auth.verify_token(authorization.removeprefix("Bearer ").strip())
        if access is None:
            raise HTTPException(status_code=401, detail="The access token is invalid or expired")
        subject = access.claims.get("sub")
        issuer = access.claims.get("iss")
        if not isinstance(subject, str) or not isinstance(issuer, str):
            raise HTTPException(
                status_code=401, detail="El token no contiene los atributos de identidad sub/iss"
            )
        return ActorIdentity(
            provider_subject=subject,
            provider_issuer=issuer,
            email=access.claims.get("email"),
            display_name=access.claims.get("name") or access.claims.get("preferred_username"),
            client_id=access.client_id,
            scopes=frozenset(access.scopes),
        )

    @router.get("/healthz", include_in_schema=False)
    async def health() -> dict[str, str]:
        return {"status": "healthy", "service": "taiga-mcp"}

    @router.get("/readyz", include_in_schema=False)
    async def readiness() -> JSONResponse:
        try:
            revision = await services.database.migration_revision()
        except Exception:
            return JSONResponse(
                {
                    "status": "not_ready",
                    "database": "unavailable_or_not_migrated",
                    "message": "The database is unavailable or the required schema is missing.",
                },
                status_code=503,
            )
        if revision != expected_revision:
            return JSONResponse(
                {
                    "status": "not_ready",
                    "database": "migration_required",
                    "message": "The database does not have the required Alembic revision.",
                    "current_migration": revision,
                    "required_migration": expected_revision,
                },
                status_code=503,
            )
        return JSONResponse({"status": "ready", "database": "available", "migration": revision})

    @router.post("/account/link/start")
    async def start_linking(actor: ActorIdentity = Depends(verified_actor)) -> dict[str, Any]:
        return await services.create_linking_url(actor)

    @router.get("/account/link", response_class=HTMLResponse)
    async def link_form(request: Request, challenge: str) -> HTMLResponse:
        if settings.auth_provider != "keycloak":
            raise HTTPException(status_code=404, detail="Interactive account linking is disabled")
        csrf = opaque_token()
        valid = False
        async with services.database.session() as db_session:
            repo = Repository(db_session, services.cipher)
            row = await repo.get_link_challenge(token_hash(challenge))
            if row is not None and row.consumed_at is None and not is_expired(row.expires_at):
                row.csrf_hash = token_hash(csrf)
                valid = True
        if not valid:
            return error_page(request, "link_invalid")
        response = render(request, "account/link.html", challenge=challenge, csrf=csrf, swarm=True)

        response.set_cookie(
            "taiga_link_csrf",
            csrf,
            secure=secure_cookie,
            httponly=True,
            samesite="strict",
            max_age=settings.link_ttl_seconds,
            path=link_cookie_path,
        )
        return response

    @router.post(
        "/account/link",
        response_class=HTMLResponse,
        name="complete_account_link",
    )
    async def complete_link(
        request: Request,
        challenge: Annotated[str, Form()],
        csrf: Annotated[str, Form()],
        method: Annotated[str, Form()],
        application_token: Annotated[str, Form()] = "",
        username: Annotated[str, Form()] = "",
        password: Annotated[str, Form()] = "",
        csrf_cookie: Annotated[str | None, Cookie(alias="taiga_link_csrf")] = None,
    ) -> HTMLResponse:
        if settings.auth_provider != "keycloak":
            raise HTTPException(status_code=404, detail="Interactive account linking is disabled")
        if not csrf_cookie or not hmac.compare_digest(csrf_cookie, csrf):
            return error_page(request, "csrf")
        async with services.database.session() as db_session:
            repo = Repository(db_session, services.cipher)
            row = await repo.get_link_challenge(token_hash(challenge))
            bad = (
                row is None
                or not row.csrf_hash
                or not hmac.compare_digest(row.csrf_hash, token_hash(csrf))
            )
        if bad:
            return error_page(request, "csrf")
        retry = f"{settings.public_path('/account/link')}?{urlencode({'challenge': challenge})}"
        try:
            if method == "application_token" and application_token:
                result = await services.validate_and_link_application_token(
                    challenge, application_token
                )
            elif method == "password" and username and password:
                result = await services.validate_and_link_password(challenge, username, password)
            else:
                return error_page(request, "incomplete", retry_url=retry)
        except TaigaMCPError as exc:
            # str(exc) was already shown by the original handler; keep it, autoescaped.
            return error_page(request, "credentials", detail=str(exc), retry_url=retry)
        response = render(
            request, "account/link_done.html", taiga_username=str(result["taiga_username"])
        )
        response.delete_cookie(
            "taiga_link_csrf",
            path=link_cookie_path,
        )
        return response

    @router.post("/account/unlink")
    async def unlink(actor: ActorIdentity = Depends(verified_actor)) -> dict[str, bool]:
        return {"unlinked": await services.revoke_account(actor)}

    @router.get("/workflows/{plan_id}/approve", response_class=HTMLResponse)
    async def approval_form(request: Request, plan_id: UUID, token: str) -> HTMLResponse:
        csrf = opaque_token()
        problem: str | None = None
        async with services.database.session() as db_session:
            repo = Repository(db_session, services.cipher)
            row = await repo.get_workflow_row(plan_id)
            if (
                row is None
                or row.approval_token_hash != token_hash(token)
                or is_expired(row.expires_at)
            ):
                problem = "approval_invalid"
            elif row.status != "preview":
                problem = "approval_done"
            else:
                steps = services._workflow_steps(row.workflow_name, row.plan_payload)
                name = _workflow_label(row.workflow_name)
        if problem:
            return error_page(request, problem)
        response = render(
            request,
            "workflows/approve.html",
            plan_id=plan_id,
            token=token,
            csrf=csrf,
            workflow_name=name,
            steps=[_describe_workflow_step(step) for step in steps],
            swarm=True,
        )
        response.set_cookie(
            "taiga_approval_csrf",
            csrf,
            secure=secure_cookie,
            httponly=True,
            samesite="strict",
            max_age=services.settings.plan_ttl_seconds,
            path=approval_cookie_path(plan_id),
        )
        return response

    @router.post(
        "/workflows/{plan_id}/approve",
        response_class=HTMLResponse,
        name="approve_workflow",
    )
    async def approve(
        request: Request,
        plan_id: UUID,
        token: Annotated[str, Form()],
        csrf: Annotated[str, Form()],
        csrf_cookie: Annotated[str | None, Cookie(alias="taiga_approval_csrf")] = None,
    ) -> HTMLResponse:
        if not csrf_cookie or not hmac.compare_digest(csrf_cookie, csrf):
            return error_page(request, "csrf")
        try:
            await services.approve_workflow(plan_id, token)
        except TaigaMCPError:
            return error_page(request, "approve_conflict")
        response = render(request, "workflows/approved.html", plan_id=plan_id)
        response.delete_cookie(
            "taiga_approval_csrf",
            path=approval_cookie_path(plan_id),
        )
        return response

    return router
