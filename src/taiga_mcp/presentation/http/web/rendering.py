"""Server-side rendering helpers: one place for CSP, cache and referrer policy."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

BASE = Path(__file__).parent
STATIC_DIR = BASE / "static"  # mount at /static/ui in the app factory
templates = Jinja2Templates(directory=BASE / "templates")  # autoescape is on for .html

# No inline script/style, no third-party origins. Tokens in URLs never leak via Referer.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self' data:; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'none'; connect-src 'none'"
    ),
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}

# key -> (status, what happened, what it means, what to do next)
ERRORS: dict[str, tuple[int, str, str, str, str]] = {
    "link_invalid": (
        410,
        "Link expired",
        "The account linking request is invalid, has expired, or has already been used.",
        "Each link expires quickly and can only be used once.",
        "Return to your MCP client and request a new account linking URL.",
    ),
    "approval_invalid": (
        410,
        "Approval link expired",
        "The approval request is invalid or expired.",
        "Each link expires quickly and covers one specific plan.",
        "Ask your MCP client to prepare the workflow again.",
    ),
    "approval_done": (
        409,
        "Plan already processed",
        "This plan was already approved or executed.",
        "There are no pending approvals for this plan.",
        "Return to your MCP client to check the status of the plan.",
    ),
    "approve_conflict": (
        409,
        "Approval unavailable",
        "Approval failed.",
        "The plan may have expired or changed state.",
        "Ask your MCP client to prepare the workflow again.",
    ),
    "csrf": (
        403,
        "Security check failed",
        "The form submission could not be verified.",
        "The submission was discarded.",
        "Reload the original link and try again.",
    ),
    "credentials": (
        400,
        "Unable to connect to Taiga",
        "Taiga rejected the credentials.",
        "Your account is still unlinked.",
        "Check your credentials and try again.",
    ),
    "incomplete": (
        422,
        "Missing details",
        "Fill in the fields for the selected connection method.",
        "The form is incomplete.",
        "Return to the form and fill in the required fields.",
    ),
    "server": (
        500,
        "An error occurred",
        "The server encountered an unexpected error.",
        "The request could not be completed.",
        "Try again shortly. If the error persists, contact your server administrator.",
    ),
}


def render(request: Request, name: str, status: int = 200, **ctx: object) -> HTMLResponse:
    response = templates.TemplateResponse(request, name, ctx, status_code=status)
    response.headers.update(SECURITY_HEADERS)
    return response


def error_page(request: Request, key: str, **ctx: object) -> HTMLResponse:
    status, title, what, meaning, nxt = ERRORS[key]
    return render(
        request,
        "errors/error.html",
        status,
        status_code=status,
        title=title,
        what=what,
        meaning=meaning,
        next=nxt,
        **ctx,
    )
