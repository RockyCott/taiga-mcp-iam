"""Identity-scoped Taiga use cases shared by MCP and HTTP presentation layers."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any
from uuid import UUID, uuid4

import httpx

from taiga_mcp.application.story_workflow import enforce_story_content_safety
from taiga_mcp.config.settings import Settings
from taiga_mcp.domain.exceptions import (
    AccountLinkRequired,
    CredentialExpired,
    WorkflowPlanExpired,
    WorkflowPlanInvalid,
    WorkflowPlanReplay,
)
from taiga_mcp.domain.models import (
    ActorIdentity,
    AuthenticationMethod,
    LinkStatus,
    StoredIdentity,
    TaigaAccount,
    TaigaCredentials,
    Verbosity,
    WorkflowStatus,
)
from taiga_mcp.infrastructure.persistence.database import Database
from taiga_mcp.infrastructure.persistence.repositories import Repository, is_expired
from taiga_mcp.infrastructure.security.crypto import CredentialCipher, opaque_token, token_hash
from taiga_mcp.infrastructure.taiga.client import TaigaClient
from taiga_mcp.infrastructure.taiga.login import TaigaLogin, login_with_password
from taiga_mcp.infrastructure.taiga.mappers import map_item
from taiga_mcp.schemas.models import (
    BugWorkflowInput,
    EpicWorkflowInput,
    ItemResponse,
    ItemSummary,
    MutationFields,
    PageResponse,
    SprintPlanWorkflowInput,
    StoryWorkflowInput,
    WorkflowExecutionResult,
    WorkflowPreview,
)


@dataclass(frozen=True, slots=True)
class RequestSession:
    actor: ActorIdentity
    identity: StoredIdentity
    account: TaigaAccount
    repository: Repository
    taiga: TaigaClient
    correlation_id: str


class ApplicationServices:
    """Transactional application facade; never stores request identity on itself."""

    def __init__(
        self,
        *,
        settings: Settings,
        database: Database,
        cipher: CredentialCipher,
        http: httpx.AsyncClient,
    ) -> None:
        self.settings = settings
        self.database = database
        self.cipher = cipher
        self.http = http
        self._local_lock = asyncio.Lock()
        self._local_login: TaigaLogin | None = None
        self._local_login_until = 0.0

    async def identity(self, actor: ActorIdentity, repository: Repository) -> StoredIdentity:
        return await repository.upsert_identity(actor)

    async def account_status(
        self, actor: ActorIdentity, *, native_token: str | None = None
    ) -> dict[str, Any]:
        async with self.database.session() as db_session:
            repo = Repository(db_session, self.cipher)
            identity = await repo.upsert_identity(actor)
            account = await self._request_account(identity, repo, native_token)
            return {
                "connected": bool(account and account.status is LinkStatus.ACTIVE),
                "status": account.status.value if account else "not_linked",
                "taiga_username": account.taiga_username if account else None,
                "taiga_user_id": account.taiga_user_id if account else None,
                "authentication_method": account.credentials.method.value if account else None,
                "taiga_instance": str(self.settings.taiga_base_url),
            }

    async def create_linking_url(
        self,
        actor: ActorIdentity,
    ) -> dict[str, Any]:
        if self.settings.auth_provider != "keycloak":
            return {
                "linking_required": False,
                "authentication_method": self.settings.auth_provider,
                "instructions": (
                    "Pass a Taiga session token in the Authorization header."
                    if self.settings.auth_provider == "taiga"
                    else "The personal account is configured on the server."
                ),
            }
        raw = opaque_token()
        expires_at = datetime.now(UTC) + timedelta(seconds=self.settings.link_ttl_seconds)

        async with self.database.session() as db_session:
            repo = Repository(db_session, self.cipher)
            identity = await repo.upsert_identity(actor)

            await repo.create_link_challenge(
                identity.id,
                token_hash(raw),
                expires_at,
            )

        return {
            "linking_required": True,
            "linking_url": self.settings.public_url(
                "/account/link",
                query={"challenge": raw},
            ),
            "expires_at": expires_at.isoformat(),
            "instructions": (
                "Open the URL in your browser. Enter your Taiga credentials "
                "only on that page. "
                "Keep credentials out of "
                "the conversation with your assistant."
            ),
        }

    async def open_session(
        self,
        actor: ActorIdentity,
        repository: Repository,
        correlation_id: str | None = None,
        *,
        native_token: str | None = None,
    ) -> RequestSession:
        identity = await repository.upsert_identity(actor)
        account = await self._request_account(identity, repository, native_token)
        if account is None or account.status is not LinkStatus.ACTIVE:
            raise AccountLinkRequired("Link a Taiga account before using these tools")
        correlation = correlation_id or str(uuid4())

        async def refresh(credentials: TaigaCredentials) -> TaigaCredentials:
            if not credentials.refresh_token:
                raise CredentialExpired("Link your Taiga account again")
            response = await self.http.post(
                f"{str(self.settings.taiga_base_url).rstrip('/')}/auth/refresh",
                json={"refresh": credentials.refresh_token},
                headers={"X-Correlation-ID": correlation},
            )
            if response.status_code != 200:
                raise CredentialExpired(
                    "Unable to renew the Taiga session. Link your account again."
                )
            payload = response.json()
            updated = TaigaCredentials(
                method=AuthenticationMethod.BEARER_TOKEN,
                access_token=payload["auth_token"],
                refresh_token=payload.get("refresh") or credentials.refresh_token,
            )
            await repository.save_account(
                identity.id,
                str(self.settings.taiga_base_url),
                account.taiga_user_id,
                account.taiga_username,
                updated,
            )
            return updated

        client = TaigaClient(
            http=self.http,
            base_url=str(self.settings.taiga_base_url),
            credentials=account.credentials,
            correlation_id=correlation,
            language=self.settings.default_language,
            refresh_callback=refresh if self.settings.auth_provider == "keycloak" else None,
            max_page_size=self.settings.max_page_size,
        )
        return RequestSession(actor, identity, account, repository, client, correlation)

    async def _request_account(
        self, identity: StoredIdentity, repository: Repository, native_token: str | None
    ) -> TaigaAccount | None:
        if self.settings.auth_provider == "keycloak":
            return await repository.get_account(identity.id, str(self.settings.taiga_base_url))
        if self.settings.auth_provider == "taiga":
            if not native_token:
                raise CredentialExpired("Supply a valid Taiga session token")
            login = TaigaLogin(
                int(identity.actor.provider_subject),
                identity.actor.display_name or "",
                TaigaCredentials(AuthenticationMethod.BEARER_TOKEN, native_token),
            )
        else:
            async with self._local_lock:
                if self._local_login is None or monotonic() >= self._local_login_until:
                    self._local_login = await login_with_password(
                        self.http,
                        str(self.settings.taiga_base_url),
                        self.settings.local_username.strip(),
                        self.settings.local_password.get_secret_value(),
                    )
                    self._local_login_until = monotonic() + 900
                login = self._local_login
        return TaigaAccount(
            identity.id,
            identity.id,
            login.user_id,
            login.username,
            login.credentials,
            LinkStatus.ACTIVE,
        )

    async def invalidate_local_login(self, credentials: TaigaCredentials) -> None:
        async with self._local_lock:
            if self._local_login is not None and self._local_login.credentials == credentials:
                self._local_login = None

    async def validate_and_link_application_token(
        self, challenge_token: str, application_token: str
    ) -> dict[str, Any]:
        credentials = TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, application_token)
        return await self._complete_link(challenge_token, credentials)

    async def _validate_link_challenge(self, challenge_token: str) -> None:
        async with self.database.session() as db_session:
            repo = Repository(db_session, self.cipher)
            challenge = await repo.get_link_challenge(token_hash(challenge_token))

            if (
                challenge is None
                or challenge.consumed_at is not None
                or is_expired(challenge.expires_at)
            ):
                raise CredentialExpired("The account linking request is invalid or has expired")

    async def validate_and_link_password(
        self, challenge_token: str, username: str, password: str
    ) -> dict[str, Any]:
        await self._validate_link_challenge(challenge_token)

        login = await login_with_password(
            self.http, str(self.settings.taiga_base_url), username, password
        )
        return await self._complete_link(
            challenge_token,
            login.credentials,
            known_user={"id": login.user_id, "username": login.username},
        )

    async def _complete_link(
        self,
        challenge_token: str,
        credentials: TaigaCredentials,
        *,
        known_user: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        digest = token_hash(challenge_token)
        async with self.database.session() as db_session:
            repo = Repository(db_session, self.cipher)
            challenge = await repo.get_link_challenge(digest)
            if (
                challenge is None
                or challenge.consumed_at is not None
                or is_expired(challenge.expires_at)
            ):
                raise CredentialExpired("The account linking request is invalid or has expired")
            user = known_user
            if user is None:
                client = TaigaClient(
                    http=self.http,
                    base_url=str(self.settings.taiga_base_url),
                    credentials=credentials,
                    correlation_id=str(uuid4()),
                    max_page_size=self.settings.max_page_size,
                )
                user = await client.get_json("/users/me")
            await repo.save_account(
                challenge.user_identity_id,
                str(self.settings.taiga_base_url),
                int(user["id"]),
                str(user["username"]),
                credentials,
            )
            challenge.consumed_at = datetime.now(UTC)
            return {"connected": True, "taiga_username": user["username"]}

    async def revoke_account(self, actor: ActorIdentity) -> bool:
        async with self.database.session() as db_session:
            repo = Repository(db_session, self.cipher)
            identity = await repo.upsert_identity(actor)
            return await repo.revoke_account(identity.id, str(self.settings.taiga_base_url))

    async def list_items(
        self,
        session: RequestSession,
        resource: str,
        *,
        params: dict[str, Any] | None = None,
        page: int = 1,
        page_size: int = 25,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> PageResponse:
        rows, total, has_next = await session.taiga.list_json(
            f"/{resource}", params=params, page=page, page_size=page_size
        )
        items = [
            map_item(
                item,
                resource=resource,
                web_base_url=str(self.settings.taiga_web_url),
                verbosity=verbosity,
            )
            for item in rows
        ]
        return PageResponse(
            items=items,
            page=page,
            page_size=min(page_size, self.settings.max_page_size),
            total=total,
            has_next=has_next,
        )

    async def get_item(
        self,
        session: RequestSession,
        resource: str,
        item_id: int,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> ItemSummary | ItemResponse:
        raw = await session.taiga.get_json(f"/{resource}/{item_id}")
        return map_item(
            raw,
            resource=resource,
            web_base_url=str(self.settings.taiga_web_url),
            verbosity=verbosity,
        )

    async def get_by_ref(
        self,
        session: RequestSession,
        resource: str,
        project_id: int,
        ref: int,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> ItemSummary | ItemResponse:
        raw = await session.taiga.get_json(
            f"/{resource}/by_ref", params={"project": project_id, "ref": ref}
        )
        return map_item(
            raw,
            resource=resource,
            web_base_url=str(self.settings.taiga_web_url),
            verbosity=verbosity,
        )

    async def create_item(
        self,
        session: RequestSession,
        resource: str,
        payload: dict[str, Any],
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> ItemSummary | ItemResponse:
        raw = await session.taiga.create(resource, payload)
        return map_item(
            raw,
            resource=resource,
            web_base_url=str(self.settings.taiga_web_url),
            verbosity=verbosity,
        )

    async def link_user_story_to_epic(
        self, session: RequestSession, epic_id: int, user_story_id: int
    ) -> dict[str, Any]:
        return await session.taiga.create(
            f"epics/{epic_id}/related_userstories", {"epic": epic_id, "user_story": user_story_id}
        )

    async def update_item(
        self,
        session: RequestSession,
        resource: str,
        item_id: int,
        version: int,
        fields: MutationFields | dict[str, Any],
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> ItemSummary | ItemResponse:
        payload = fields.taiga_payload() if isinstance(fields, MutationFields) else fields
        raw = await session.taiga.update(resource, item_id, payload, version=version)
        return map_item(
            raw,
            resource=resource,
            web_base_url=str(self.settings.taiga_web_url),
            verbosity=verbosity,
        )

    async def preview_workflow(
        self,
        session: RequestSession,
        workflow: str,
        payload_model: (
            EpicWorkflowInput | StoryWorkflowInput | BugWorkflowInput | SprintPlanWorkflowInput
        ),
        *,
        dry_run: bool,
    ) -> WorkflowPreview:
        payload = payload_model.model_dump(mode="json")
        if workflow == "create_user_story_with_tasks":
            enforce_story_content_safety(str(payload.get("description", "")))
        elif workflow == "create_epic_with_user_stories":
            for story in payload.get("stories", []):
                enforce_story_content_safety(str(story.get("description", "")))
        await session.taiga.get_json(f"/projects/{payload['project_id']}")
        request_hash = hashlib.sha256(
            json.dumps({"workflow": workflow, "payload": payload}, sort_keys=True).encode()
        ).hexdigest()
        steps = self._workflow_steps(workflow, payload)
        warnings = ["Taiga handles each request separately. A workflow can partially succeed."]
        if dry_run:
            return WorkflowPreview(
                workflow=workflow,
                mode="dry_run",
                steps=steps,
                warnings=warnings,
                request_hash=request_hash,
            )
        approval_token = opaque_token()
        expires_at = datetime.now(UTC) + timedelta(seconds=self.settings.plan_ttl_seconds)
        row = await session.repository.create_workflow_plan(
            actor_id=session.identity.id,
            workflow_name=workflow,
            request_hash=request_hash,
            payload=payload,
            approval_hash=token_hash(approval_token),
            expires_at=expires_at,
        )

        return WorkflowPreview(
            plan_id=str(row.id),
            workflow=workflow,
            mode="approval_required",
            expires_at=expires_at,
            approval_url=self.settings.public_url(
                f"/workflows/{row.id}/approve",
                query={"token": approval_token},
            ),
            steps=steps,
            warnings=warnings,
            request_hash=request_hash,
        )

    @staticmethod
    def _workflow_steps(workflow: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
        if workflow == "create_epic_with_user_stories":
            return [
                {"order": 1, "operation": "create_epic", "subject": payload["title"]},
                *[
                    {
                        "order": i + 2,
                        "operation": "create_user_story_and_link",
                        "subject": s["subject"],
                    }
                    for i, s in enumerate(payload["stories"])
                ],
            ]
        if workflow == "create_user_story_with_tasks":
            return [
                {"order": 1, "operation": "create_user_story", "subject": payload["subject"]},
                *[
                    {"order": i + 2, "operation": "create_task", "subject": t["subject"]}
                    for i, t in enumerate(payload["tasks"])
                ],
            ]
        if workflow == "create_bug_with_reproduction_steps":
            return [{"order": 1, "operation": "create_issue", "subject": payload["title"]}]
        if workflow == "plan_sprint_from_backlog":
            return [
                {
                    "order": 1,
                    "operation": "assign_story_to_sprint",
                    "user_story_id": story_id,
                    "sprint_id": payload["sprint_id"],
                }
                for story_id in payload["user_story_ids"]
            ]
        raise WorkflowPlanInvalid(f"Flujo de trabajo no admitido: {workflow}")

    async def approve_workflow(self, plan_id: UUID, approval_token: str) -> None:
        async with self.database.session() as db_session:
            repo = Repository(db_session, self.cipher)
            row = await repo.get_workflow_row(plan_id, for_update=True)
            if row is None or row.approval_token_hash != token_hash(approval_token):
                raise WorkflowPlanInvalid("Unknown approval request")
            if is_expired(row.expires_at):
                row.status = WorkflowStatus.EXPIRED.value
                raise WorkflowPlanExpired("The workflow approval expired")
            if row.status != WorkflowStatus.PREVIEW.value:
                raise WorkflowPlanReplay("The workflow was already approved or executed")
            row.status = WorkflowStatus.APPROVED.value
            row.approved_at = datetime.now(UTC)

    async def execute_workflow(
        self, session: RequestSession, plan_id: UUID
    ) -> WorkflowExecutionResult:
        row = await session.repository.get_workflow_row(plan_id, for_update=True)
        if row is None or row.actor_id != session.identity.id:
            raise WorkflowPlanInvalid("No matching plan was found for this identity")
        if is_expired(row.expires_at):
            row.status = WorkflowStatus.EXPIRED.value
            raise WorkflowPlanExpired("The workflow plan expired")
        if row.status != WorkflowStatus.APPROVED.value:
            raise WorkflowPlanReplay(
                "The workflow needs browser approval or has already been executed"
            )
        expected_hash = hashlib.sha256(
            json.dumps(
                {"workflow": row.workflow_name, "payload": row.plan_payload},
                sort_keys=True,
            ).encode()
        ).hexdigest()
        if not hmac.compare_digest(expected_hash, row.request_hash):
            raise WorkflowPlanInvalid("The stored plan does not match its fingerprint")
        row.status = WorkflowStatus.RUNNING.value
        completed: list[dict[str, Any]] = []
        created: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        try:
            if row.workflow_name == "create_epic_with_user_stories":
                await self._execute_epic(session, row.plan_payload, completed, created, errors)
            elif row.workflow_name == "create_user_story_with_tasks":
                await self._execute_story(session, row.plan_payload, completed, created, errors)
            elif row.workflow_name == "create_bug_with_reproduction_steps":
                await self._execute_bug(session, row.plan_payload, completed, created)
            elif row.workflow_name == "plan_sprint_from_backlog":
                await self._execute_sprint_plan(session, row.plan_payload, completed)
            else:
                raise WorkflowPlanInvalid("El flujo almacenado no es compatible")
        except Exception as exc:
            errors.append(
                {"step": len(completed) + 1, "error": type(exc).__name__, "message": str(exc)}
            )
        status = "succeeded" if not errors else ("partial" if completed else "failed")
        row.status = status
        row.completed_steps = completed
        row.created_resources = created
        row.finished_at = datetime.now(UTC)
        return WorkflowExecutionResult(
            plan_id=str(row.id),
            workflow=row.workflow_name,
            status=status,
            completed_steps=completed,
            created_resources=created,
            errors=errors,
        )

    async def _execute_epic(
        self,
        session: RequestSession,
        payload: dict[str, Any],
        completed: list[dict[str, Any]],
        created: list[dict[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        epic = await session.taiga.create(
            "epics",
            {
                "project": payload["project_id"],
                "subject": payload["title"],
                "description": payload["description"],
                "tags": payload.get("tags", []),
            },
        )
        created.append({"type": "epic", "id": epic["id"], "ref": epic.get("ref")})
        completed.append({"operation": "create_epic", "id": epic["id"]})
        for story in payload["stories"]:
            try:
                description = self._story_description(story)
                body: dict[str, Any] = {
                    "project": payload["project_id"],
                    "subject": story["subject"],
                    "description": description,
                    "tags": story.get("tags", []),
                }
                if story.get("assignee_id"):
                    body["assigned_to"] = story["assignee_id"]
                user_story = await session.taiga.create("userstories", body)
                created.append(
                    {"type": "user_story", "id": user_story["id"], "ref": user_story.get("ref")}
                )
                try:
                    await self.link_user_story_to_epic(session, epic["id"], user_story["id"])
                except Exception as exc:
                    completed.append({"operation": "create_user_story", "id": user_story["id"]})
                    errors.append(
                        {
                            "operation": "link_user_story_to_epic",
                            "epic_id": epic["id"],
                            "user_story_id": user_story["id"],
                            "error": type(exc).__name__,
                            "message": str(exc),
                        }
                    )
                    continue
                completed.append(
                    {"operation": "create_and_link_user_story", "id": user_story["id"]}
                )
            except Exception as exc:
                errors.append(
                    {
                        "operation": "create_user_story",
                        "subject": story["subject"],
                        "error": type(exc).__name__,
                        "message": str(exc),
                    }
                )

    async def _execute_story(
        self,
        session: RequestSession,
        payload: dict[str, Any],
        completed: list[dict[str, Any]],
        created: list[dict[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        body: dict[str, Any] = {
            "project": payload["project_id"],
            "subject": payload["subject"],
            "description": self._story_description(payload),
        }
        if payload.get("milestone_id"):
            body["milestone"] = payload["milestone_id"]
        if payload.get("assignee_id"):
            body["assigned_to"] = payload["assignee_id"]
        story = await session.taiga.create("userstories", body)
        created.append({"type": "user_story", "id": story["id"], "ref": story.get("ref")})
        completed.append({"operation": "create_user_story", "id": story["id"]})
        for task in payload["tasks"]:
            try:
                task_body: dict[str, Any] = {
                    "project": payload["project_id"],
                    "user_story": story["id"],
                    "subject": task["subject"],
                    "description": task.get("description", ""),
                }
                if task.get("assignee_id"):
                    task_body["assigned_to"] = task["assignee_id"]
                created_task = await session.taiga.create("tasks", task_body)
                created.append(
                    {"type": "task", "id": created_task["id"], "ref": created_task.get("ref")}
                )
                completed.append({"operation": "create_task", "id": created_task["id"]})
            except Exception as exc:
                errors.append(
                    {
                        "operation": "create_task",
                        "subject": task["subject"],
                        "error": type(exc).__name__,
                        "message": str(exc),
                    }
                )

    async def _execute_bug(
        self,
        session: RequestSession,
        payload: dict[str, Any],
        completed: list[dict[str, Any]],
        created: list[dict[str, Any]],
    ) -> None:
        lines = [
            "## Environment",
            payload["environment"],
            "",
            "## Preconditions",
            *[f"- {item}" for item in payload["preconditions"]],
            "",
            "## Steps to reproduce",
            *[f"{i}. {item}" for i, item in enumerate(payload["reproduction_steps"], 1)],
            "",
            "## Expected result",
            payload["expected_result"],
            "",
            "## Actual result",
            payload["actual_result"],
        ]
        body: dict[str, Any] = {
            "project": payload["project_id"],
            "subject": payload["title"].strip(),
            "description": "\n".join(lines),
            "type": payload["issue_type_id"],
            "priority": payload["priority_id"],
            "severity": payload["severity_id"],
        }
        if payload.get("assignee_id"):
            body["assigned_to"] = payload["assignee_id"]
        issue = await session.taiga.create("issues", body)
        created.append({"type": "issue", "id": issue["id"], "ref": issue.get("ref")})
        completed.append({"operation": "create_issue", "id": issue["id"]})

    async def _execute_sprint_plan(
        self,
        session: RequestSession,
        payload: dict[str, Any],
        completed: list[dict[str, Any]],
    ) -> None:
        bulk_stories = [
            {"us_id": story_id, "order": index * 10}
            for index, story_id in enumerate(payload["user_story_ids"], start=1)
        ]
        await session.taiga.request(
            "POST",
            "/userstories/bulk_update_milestone",
            json={
                "project_id": payload["project_id"],
                "milestone_id": payload["sprint_id"],
                "bulk_stories": bulk_stories,
            },
            expected=(204,),
        )
        completed.extend(
            {
                "operation": "assign_story_to_sprint",
                "user_story_id": story_id,
                "sprint_id": payload["sprint_id"],
            }
            for story_id in payload["user_story_ids"]
        )

    @staticmethod
    def _story_description(payload: dict[str, Any]) -> str:
        description = str(payload.get("description", ""))
        criteria = payload.get("acceptance_criteria", [])
        if not criteria:
            return description
        return f"{description}\n\n## Acceptance criteria\n" + "\n".join(
            f"- {item}" for item in criteria
        )
