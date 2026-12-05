"""Central asynchronous Taiga API client with bounded safe retries."""

from __future__ import annotations

import asyncio
import json as jsonlib
import random
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from typing import Any, Literal

import httpx

from taiga_mcp.domain.exceptions import (
    UnexpectedUpstreamResponse,
    UpstreamConflict,
    UpstreamForbidden,
    UpstreamNotFound,
    UpstreamRateLimited,
    UpstreamTimeout,
    UpstreamUnauthorized,
    UpstreamUnavailable,
    UpstreamValidationError,
)
from taiga_mcp.domain.models import TaigaCredentials

RefreshCallback = Callable[[TaigaCredentials], Awaitable[TaigaCredentials]]


class TaigaClient:
    """A credential-bound client. Instances are per request/account, never global."""

    SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

    def __init__(
        self,
        *,
        http: httpx.AsyncClient,
        base_url: str,
        credentials: TaigaCredentials,
        correlation_id: str,
        language: str = "en",
        refresh_callback: RefreshCallback | None = None,
        max_page_size: int = 100,
    ) -> None:
        self._http = http
        self._base_url = base_url.rstrip("/")
        self._credentials = credentials
        self._correlation_id = correlation_id
        self._language = language
        self._refresh_callback = refresh_callback
        self._max_page_size = max_page_size

    async def request(
        self,
        method: Literal["GET", "POST", "PATCH", "PUT", "DELETE"],
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Mapping[str, Any] | list[Any] | None = None,
        expected: tuple[int, ...] = (200,),
    ) -> httpx.Response:
        if not path.startswith("/") or "//" in path or ".." in path:
            raise ValueError(
                "Las rutas de la API de Taiga deben ser absolutas, normalizadas e internas"
            )
        attempts = 3 if method in self.SAFE_METHODS else 1
        refreshed = False
        for attempt in range(attempts):
            headers = {
                "Authorization": self._credentials.authorization_value(),
                "Accept": "application/json",
                "Accept-Language": self._language,
                "X-Correlation-ID": self._correlation_id,
            }
            try:
                response = await self._http.request(
                    method,
                    f"{self._base_url}{path}",
                    params=params,
                    json=json,
                    headers=headers,
                )
            except httpx.TimeoutException as exc:
                if attempt + 1 < attempts:
                    await self._backoff(attempt)
                    continue
                raise UpstreamTimeout("The Taiga request timed out") from exc
            except httpx.NetworkError as exc:
                if attempt + 1 < attempts:
                    await self._backoff(attempt)
                    continue
                raise UpstreamUnavailable("The connection to Taiga failed") from exc

            if response.status_code == 401 and not refreshed and method in self.SAFE_METHODS:
                if self._refresh_callback and self._credentials.refresh_token:
                    self._credentials = await self._refresh_callback(self._credentials)
                    refreshed = True
                    continue
            if response.status_code in expected:
                return response
            if response.status_code in {429, 502, 503, 504} and attempt + 1 < attempts:
                retry_after = response.headers.get("retry-after")
                if retry_after and retry_after.isdigit():
                    await asyncio.sleep(min(float(retry_after), 10.0))
                else:
                    await self._backoff(attempt)
                continue
            self._raise(response)
        raise UpstreamUnavailable("All retry attempts for the Taiga request failed")

    async def get_json(
        self, path: str, *, params: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        response = await self.request("GET", path, params=params)
        data = self._parse_json(response)
        if not isinstance(data, dict):
            raise UnexpectedUpstreamResponse("Taiga returned an unexpected object format")
        return data

    async def list_json(
        self,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        page: int = 1,
        page_size: int | None = 25,
    ) -> tuple[list[dict[str, Any]], int | None, bool]:
        query = dict(params or {})
        query.update({"page": page})
        response = await self.request("GET", path, params=query, expected=(200,))
        data = self._parse_json(response)
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise UnexpectedUpstreamResponse("Taiga returned an unexpected list format")
        # Internal callers can request the whole upstream page before applying local filters.
        items = data if page_size is None else data[: min(max(page_size, 1), self._max_page_size)]
        total_header = response.headers.get("x-pagination-count")
        total = int(total_header) if total_header and total_header.isdigit() else None
        has_next = bool(response.headers.get("x-pagination-next"))
        return items, total, has_next

    async def create(self, resource: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        response = await self.request("POST", f"/{resource}", json=payload, expected=(200, 201))
        data = self._parse_json(response)
        if not isinstance(data, dict):
            raise UnexpectedUpstreamResponse("Taiga returned a non-object response after creation")
        return data

    async def update(
        self, resource: str, item_id: int, payload: Mapping[str, Any], *, version: int
    ) -> dict[str, Any]:
        body = dict(payload)
        body["version"] = version
        response = await self.request("PATCH", f"/{resource}/{item_id}", json=body, expected=(200,))
        data = self._parse_json(response)
        if not isinstance(data, dict):
            raise UnexpectedUpstreamResponse("Taiga returned a non-object response after update")
        return data

    async def paginate_all(
        self,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        max_items: int = 200,
    ) -> AsyncIterator[dict[str, Any]]:
        page = 1
        yielded = 0
        while yielded < max_items:
            items, _, has_next = await self.list_json(
                path, params=params, page=page, page_size=min(100, max_items - yielded)
            )
            for item in items:
                yield item
                yielded += 1
                if yielded >= max_items:
                    return
            if not has_next or not items:
                return
            page += 1

    @staticmethod
    async def _backoff(attempt: int) -> None:
        await asyncio.sleep(min(0.2 * (2**attempt) + random.uniform(0, 0.1), 2.0))

    @staticmethod
    def _parse_json(response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise UnexpectedUpstreamResponse(
                f"Taiga returned non-JSON content (HTTP {response.status_code})"
            ) from exc

    @classmethod
    def _raise(cls, response: httpx.Response) -> None:
        message = cls._safe_error(response)
        status = response.status_code
        if status == 401:
            raise UpstreamUnauthorized(message)
        if status == 403:
            raise UpstreamForbidden(message)
        if status == 404:
            raise UpstreamNotFound(message)
        if status in {400, 422}:
            if "version" in message.casefold():
                raise UpstreamConflict(message)
            raise UpstreamValidationError(message)
        if status == 409:
            raise UpstreamConflict(message)
        if status == 429:
            raise UpstreamRateLimited(message)
        if status >= 500:
            raise UpstreamUnavailable(message)
        raise UnexpectedUpstreamResponse(message)

    @staticmethod
    def _safe_error(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return f"The Taiga request failed with HTTP {response.status_code}"
        if isinstance(body, dict):
            safe = TaigaClient._redact(body)
            rendered = jsonlib.dumps(safe, ensure_ascii=False)
            return rendered[:2000]
        return f"The Taiga request failed with HTTP {response.status_code}"

    @staticmethod
    def _redact(value: Any) -> Any:
        """Elimina recursivamente campos sensibles de errores no confiables de Taiga."""

        sensitive = ("token", "password", "contraseña", "secret", "authorization", "cookie")
        if isinstance(value, dict):
            return {
                str(key): "[REDACTADO]"
                if any(term in str(key).casefold() for term in sensitive)
                else TaigaClient._redact(item)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [TaigaClient._redact(item) for item in value]
        return value
