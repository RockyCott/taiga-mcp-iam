"""Taiga DTOs and stable MCP response contracts."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from taiga_mcp.domain.models import Verbosity


class TaigaItemDTO(BaseModel):
    """Tolerant upstream DTO shared by Taiga work-item representations."""

    model_config = ConfigDict(extra="allow")

    id: int
    ref: int | None = None
    project: int | None = None
    subject: str | None = None
    name: str | None = None
    slug: str | None = None
    description: str | None = None
    version: int | None = None
    status: int | None = None
    status_extra_info: dict[str, Any] | None = None
    assigned_to: int | None = None
    assigned_to_extra_info: dict[str, Any] | None = None
    milestone: int | None = None
    user_story: int | None = None
    is_blocked: bool | None = None
    blocked_note: str | None = None
    tags: list[Any] | None = None
    created_date: datetime | None = None
    modified_date: datetime | None = None
    project_extra_info: dict[str, Any] | None = None


class ItemSummary(BaseModel):
    id: int
    ref: int | None = None
    project_id: int | None = None
    subject: str
    status_id: int | None = None
    status_name: str | None = None
    assignee_id: int | None = None
    assignee_name: str | None = None
    version: int | None = None
    is_blocked: bool | None = None
    url: str | None = None


class ItemResponse(ItemSummary):
    description: str | None = None
    milestone_id: int | None = None
    user_story_id: int | None = None
    tags: list[Any] = Field(default_factory=list)
    blocked_note: str | None = None
    created_at: datetime | None = None
    modified_at: datetime | None = None
    assignee_ids: list[int] | None = None
    points_by_role: dict[str, int] | None = None
    extra: dict[str, Any] | None = None


class PageResponse(BaseModel):
    items: list[ItemSummary | ItemResponse]
    page: int
    page_size: int
    total: int | None = None
    has_next: bool = False


class OperationResult(BaseModel):
    ok: bool
    operation: str
    item: ItemSummary | ItemResponse | None = None
    message: str | None = None
    correlation_id: str


class ErrorResult(BaseModel):
    ok: Literal[False] = False
    error_code: str
    message: str
    correlation_id: str
    retryable: bool = False
    linking_url: str | None = None


class ProjectFilters(BaseModel):
    project_id: int = Field(gt=0)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)
    status_id: int | None = Field(default=None, gt=0)
    assignee_id: int | None = Field(default=None, gt=0)
    milestone_id: int | None = Field(default=None, gt=0)
    tags: list[str] = Field(default_factory=list, max_length=20)
    verbosity: Verbosity = Verbosity.STANDARD


class MutationFields(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = Field(default=None, max_length=100_000)
    status: int | None = Field(default=None, gt=0)
    assigned_to: int | None = Field(default=None, gt=0)
    milestone: int | None = Field(default=None, gt=0)
    tags: list[str] | None = Field(default=None, max_length=20)
    is_blocked: bool | None = None
    blocked_note: str | None = Field(default=None, max_length=10_000)

    def taiga_payload(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


StoryTag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
StoryComment = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)
]
StoryAssignees = Annotated[
    list[Annotated[int, Field(gt=0)]],
    Field(max_length=100, description="User IDs returned by find_project_member as user_id."),
]


class StoryEstimate(BaseModel):
    role_id: int = Field(gt=0, description="ID of a project role that supports estimates.")
    point_id: int = Field(gt=0, description="ID of a project point option.")


StoryEstimates = Annotated[list[StoryEstimate], Field(max_length=50)]


class StoryMutationFields(MutationFields):
    assigned_users: StoryAssignees | None = None
    points: StoryEstimates | None = None


class StoryDraft(BaseModel):
    subject: str = Field(min_length=1, max_length=500)
    description: str = Field(default="", max_length=100_000)
    acceptance_criteria: list[str] = Field(default_factory=list, max_length=50)
    assignee_id: int | None = Field(default=None, gt=0)
    tags: list[str] = Field(default_factory=list, max_length=20)


class TaskDraft(BaseModel):
    subject: str = Field(min_length=1, max_length=500)
    description: str = Field(default="", max_length=100_000)
    assignee_id: int | None = Field(default=None, gt=0)


class EpicWorkflowInput(BaseModel):
    project_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(default="", max_length=100_000)
    stories: list[StoryDraft] = Field(min_length=1, max_length=25)
    tags: list[str] = Field(default_factory=list, max_length=20)


class StoryWorkflowInput(BaseModel):
    project_id: int = Field(gt=0)
    subject: str = Field(min_length=1, max_length=500)
    description: str = Field(default="", max_length=100_000)
    acceptance_criteria: list[str] = Field(default_factory=list, max_length=50)
    tasks: list[TaskDraft] = Field(min_length=1, max_length=25)
    milestone_id: int | None = Field(default=None, gt=0)
    assignee_id: int | None = Field(default=None, gt=0)


class BugWorkflowInput(BaseModel):
    project_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=500)
    environment: str = Field(min_length=1, max_length=10_000)
    preconditions: list[str] = Field(default_factory=list, max_length=50)
    reproduction_steps: list[str] = Field(min_length=1, max_length=50)
    expected_result: str = Field(min_length=1, max_length=20_000)
    actual_result: str = Field(min_length=1, max_length=20_000)
    issue_type_id: int = Field(gt=0)
    priority_id: int = Field(gt=0)
    severity_id: int = Field(gt=0)
    assignee_id: int | None = Field(default=None, gt=0)


class SprintPlanWorkflowInput(BaseModel):
    project_id: int = Field(gt=0)
    sprint_id: int = Field(gt=0)
    user_story_ids: list[int] = Field(min_length=1, max_length=25)

    @field_validator("user_story_ids")
    @classmethod
    def unique_story_ids(cls, value: list[int]) -> list[int]:
        if any(item <= 0 for item in value):
            raise ValueError("los IDs de historias deben ser positivos")
        if len(set(value)) != len(value):
            raise ValueError("story IDs must be unique")
        return value


class RequirementBreakdownInput(BaseModel):
    requirement: str = Field(min_length=10, max_length=20_000)
    business_context: str = Field(default="", max_length=20_000)
    stakeholders: list[str] = Field(default_factory=list, max_length=20)
    known_outcomes: list[str] = Field(default_factory=list, max_length=25)
    technical_areas: list[str] = Field(default_factory=list, max_length=25)


class AcceptanceScenarioInput(BaseModel):
    """Acceptance scenario explicitly supplied by the user."""

    name: str = Field(min_length=1, max_length=250)
    given: str = Field(min_length=1, max_length=5_000)
    when: str = Field(min_length=1, max_length=5_000)
    then: str = Field(min_length=1, max_length=5_000)


class UserStoryPreparationInput(BaseModel):
    """User-confirmed data used to prepare a story draft."""

    subject: str | None = Field(default=None, min_length=1, max_length=500)
    source: str = Field(min_length=1, max_length=20_000)
    role: str | None = Field(default=None, min_length=1, max_length=1_000)
    objective: str | None = Field(default=None, min_length=1, max_length=5_000)
    benefit: str | None = Field(default=None, min_length=1, max_length=5_000)
    functional_requirements: list[Annotated[str, Field(min_length=1, max_length=5_000)]] = Field(
        default_factory=list, max_length=50
    )
    acceptance_scenarios: list[AcceptanceScenarioInput] = Field(default_factory=list, max_length=25)
    complementary_information: dict[str, str] = Field(default_factory=dict)
    non_functional_requirements: dict[str, str] = Field(default_factory=dict)
    technical_details: str | None = Field(default=None, max_length=20_000)
    data_model: str | None = Field(default=None, max_length=20_000)
    image_url: str | None = Field(default=None, max_length=2_048)
    file_url: str | None = Field(default=None, max_length=2_048)


class UserStoryValidationInput(BaseModel):
    """Proposed final content for deterministic validation."""

    subject: str | None = Field(default=None, min_length=1, max_length=500)
    description: str = Field(min_length=1, max_length=100_000)


class SprintInput(BaseModel):
    project_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=250)
    estimated_start: date
    estimated_finish: date

    @field_validator("estimated_finish")
    @classmethod
    def finish_is_required(cls, value: date) -> date:
        return value


class WorkflowPreview(BaseModel):
    plan_id: str | None = None
    workflow: str
    mode: Literal["dry_run", "approval_required"]
    expires_at: datetime | None = None
    approval_url: str | None = None
    steps: list[dict[str, Any]]
    warnings: list[str] = Field(default_factory=list)
    request_hash: str


class WorkflowExecutionResult(BaseModel):
    plan_id: str
    workflow: str
    status: Literal["succeeded", "partial", "failed"]
    completed_steps: list[dict[str, Any]]
    created_resources: list[dict[str, Any]]
    errors: list[dict[str, Any]]
