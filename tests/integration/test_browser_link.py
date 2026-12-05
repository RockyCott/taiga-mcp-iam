from html.parser import HTMLParser

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.presentation.http.routes import create_router
from taiga_mcp.presentation.http.web.rendering import STATIC_DIR


class LinkForms(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.forms: dict[str, tuple[str, dict[str, str]]] = {}
        self._fields: dict[str, str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "form":
            assert self._fields is None
            form_id, action = attributes.get("id"), attributes.get("action")
            assert form_id and action and attributes.get("method") == "post"
            self._fields = {}
            self.forms[form_id] = (action, self._fields)
        elif tag == "input" and self._fields is not None:
            name = attributes.get("name")
            if name:
                self._fields[name] = attributes.get("value") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._fields = None


@pytest.mark.integration
@pytest.mark.parametrize(
    ("form_id", "method", "credentials"),
    [
        ("password-form", "password", {"username": "bloom-demo", "password": "demo-password"}),
        ("token-form", "application_token", {"application_token": "demo-application-token"}),
    ],
)
async def test_each_rendered_form_posts_its_own_credentials(
    services: ApplicationServices, form_id: str, method: str, credentials: dict[str, str]
) -> None:
    app = FastAPI()
    app.include_router(create_router(services, None))
    app.mount("/static/ui", StaticFiles(directory=STATIC_DIR), name="portal-static")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        start = await client.post("/account/link/start")
        page = await client.get(start.json()["linking_url"])
        assert page.status_code == 200
        forms = LinkForms()
        forms.feed(page.text)
        assert set(forms.forms) == {"password-form", "token-form"}
        action, fields = forms.forms[form_id]
        assert action == "/account/link"
        assert 'href="/static/ui/css/bloom.css"' in page.text
        assert 'src="/static/ui/js/portal.js"' in page.text
        assert fields["method"] == method
        assert set(fields) == {"challenge", "csrf", "method", *credentials}

        user = {"id": 11, "username": "bloom-demo"}
        with respx.mock:
            respx.post("https://taiga.example/api/v1/auth").respond(
                200, json={**user, "auth_token": "demo-bearer"}
            )
            respx.get("https://taiga.example/api/v1/users/me").respond(200, json=user)
            result = await client.post(action, data={**fields, **credentials})

        assert result.status_code == 200
        assert "Taiga account connected" in result.text
        assert "bloom-demo" in result.text
        assert result.headers["cache-control"] == "no-store"
