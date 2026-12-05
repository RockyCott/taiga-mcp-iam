"""Bloom styling for the optional FastAPI developer console."""

from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html, get_swagger_ui_oauth2_redirect_html
from fastapi.responses import HTMLResponse


def mount_api_docs(app: FastAPI) -> None:
    openapi_path = app.openapi_url
    redirect_path = app.swagger_ui_oauth2_redirect_url
    if not openapi_path:
        return

    async def swagger_ui_html(request: Request) -> HTMLResponse:
        prefix = request.scope.get("root_path", "").rstrip("/")
        stylesheet = request.url_for("portal-static", path="css/swagger.css").path
        response = get_swagger_ui_html(
            openapi_url=prefix + openapi_path,
            title=f"{app.title} - Swagger UI",
            swagger_css_url=stylesheet,
            oauth2_redirect_url=prefix + redirect_path if redirect_path else None,
            init_oauth=app.swagger_ui_init_oauth,
            swagger_ui_parameters=app.swagger_ui_parameters,
        )
        # The generated console's UI strings are in English.
        html = bytes(response.body).replace(b"<html>", b'<html lang="en">', 1)
        return HTMLResponse(html)

    app.add_route("/docs", swagger_ui_html, include_in_schema=False)

    if redirect_path:

        async def swagger_ui_redirect(_request: Request) -> HTMLResponse:
            return get_swagger_ui_oauth2_redirect_html()

        app.add_route(redirect_path, swagger_ui_redirect, include_in_schema=False)
