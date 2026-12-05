from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from taiga_mcp.domain.models import AuthenticationMethod, TaigaCredentials, Verbosity
from taiga_mcp.infrastructure.taiga.mappers import map_item
from taiga_mcp.schemas.models import EpicWorkflowInput, StoryDraft


def test_application_token_uses_taiga_application_scheme() -> None:
    credentials = TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, "secret")
    assert credentials.authorization_value() == "Application secret"


def test_mapper_keeps_internal_id_and_display_ref_distinct() -> None:
    mapped = map_item(
        {
            "id": 987,
            "ref": 42,
            "project": 3,
            "subject": "A story",
            "version": 7,
            "status": 10,
            "status_extra_info": {"name": "Ready"},
            "project_extra_info": {"slug": "alpha"},
            "modified_date": datetime.now(UTC).isoformat(),
        },
        resource="userstories",
        web_base_url="https://taiga.example",
        verbosity=Verbosity.STANDARD,
    )
    assert mapped.id == 987
    assert mapped.ref == 42
    assert mapped.version == 7
    assert mapped.url == "https://taiga.example/project/alpha/us/42"


def test_minimal_mapping_omits_description() -> None:
    mapped = map_item(
        {"id": 1, "ref": 2, "subject": "Small", "description": "large"},
        resource="tasks",
        web_base_url="https://taiga.example",
        verbosity=Verbosity.MINIMAL,
    )
    assert "description" not in mapped.model_dump()


def test_workflow_item_limit_is_validated() -> None:
    with pytest.raises(ValidationError):
        EpicWorkflowInput(
            project_id=1,
            title="Epic",
            stories=[StoryDraft(subject=f"S{i}") for i in range(26)],
        )
