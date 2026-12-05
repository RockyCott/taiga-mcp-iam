"""Development previews for the browser portal."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from taiga_mcp.presentation.http.web.rendering import (
    error_page,
    render,
)

router = APIRouter(prefix="/dev/ui", tags=["UI Preview"])


@router.get("/link", response_class=HTMLResponse)
async def preview_link(request: Request) -> HTMLResponse:
    return render(
        request,
        "account/link.html",
        challenge="preview-challenge",
        csrf="preview-csrf",
        swarm=True,
    )


@router.get("/link/success", response_class=HTMLResponse)
async def preview_link_success(request: Request) -> HTMLResponse:
    return render(
        request,
        "account/link_done.html",
        taiga_username="demo.tester",
    )


@router.get("/workflow", response_class=HTMLResponse)
async def preview_workflow(request: Request) -> HTMLResponse:
    return render(
        request,
        "workflows/approve.html",
        plan_id="123e4567-e89b-12d3-a456-426614174000",
        token="preview-token",  # noqa: S106 - placeholder value used in a development-only view
        csrf="preview-csrf",
        workflow_name="Create a user story and tasks",
        steps=[
            "Create a user story in the Taiga project.",
            "Assign the story to the development sprint.",
            "Create frontend implementation tasks.",
            "Create backend implementation tasks.",
            "Create QA validation tasks.",
        ],
        swarm=True,
    )


@router.get("/workflow/success", response_class=HTMLResponse)
async def preview_workflow_success(request: Request) -> HTMLResponse:
    return render(
        request,
        "workflows/approved.html",
        plan_id="123e4567-e89b-12d3-a456-426614174000",
    )


@router.get("/error/{kind}", response_class=HTMLResponse)
async def preview_error(
    request: Request,
    kind: str,
) -> HTMLResponse:
    allowed = {
        "link_invalid",
        "approval_invalid",
        "approval_done",
        "csrf",
        "incomplete",
        "credentials",
        "approve_conflict",
    }

    if kind not in allowed:
        return error_page(request, "link_invalid")

    return error_page(request, kind)
