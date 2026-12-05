from __future__ import annotations

import re

import pytest

from taiga_mcp.application.prompt_registry import prompt_registry
from taiga_mcp.application.story_workflow import (
    enforce_story_content_safety,
    prepare_user_story,
    validate_user_story,
)
from taiga_mcp.domain.exceptions import InputValidationError
from taiga_mcp.schemas.models import (
    AcceptanceScenarioInput,
    UserStoryPreparationInput,
)


def complete_request() -> UserStoryPreparationInput:
    return UserStoryPreparationInput(
        subject="Download the payroll report as a PDF",
        source="The payroll team confirmed the request.",
        role="payroll analyst",
        objective="download the payroll report as a PDF",
        benefit="keep a verifiable copy of the report",
        functional_requirements=["The system must allow the confirmed report to be downloaded"],
        acceptance_scenarios=[
            AcceptanceScenarioInput(
                name="Authorized download",
                given="the report is available and the user is authorized",
                when="the analyst requests a PDF download",
                then="the system returns the report file",
            )
        ],
    )


def test_prepare_complete_story_builds_valid_non_persistent_draft() -> None:
    result = prepare_user_story(complete_request())
    validation = validate_user_story(result["draft"], result["known_information"]["subject"])

    assert result["ready"] is True
    assert result["persisted"] is False
    assert result["missing_required"] == []
    assert "source" not in result
    assert "**Given**" in result["draft"]
    assert validation["ready"] is True


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("subject", "subject"),
        ("role", "role"),
        ("objective", "objective"),
        ("benefit", "benefit"),
    ],
)
def test_prepare_reports_each_missing_essential_field(field: str, expected: str) -> None:
    values = complete_request().model_dump()
    values[field] = None
    result = prepare_user_story(UserStoryPreparationInput.model_validate(values))

    assert result["ready"] is False
    assert result["draft"] is None
    assert expected in {item["field"] for item in result["missing_required"]}


def test_optional_sections_can_be_omitted() -> None:
    result = prepare_user_story(complete_request())
    assert "Supplementary information" not in result["draft"]
    assert "Data model" not in result["draft"]


def test_mentioned_attachment_requires_a_real_url() -> None:
    values = complete_request().model_dump()
    values["source"] = "Attach the screenshot to the story."
    result = prepare_user_story(UserStoryPreparationInput.model_validate(values))

    assert result["ready"] is False
    assert "image_url" in {item["field"] for item in result["missing_required"]}


def test_prepare_does_not_reproduce_a_supplied_password() -> None:
    values = complete_request().model_dump()
    values["technical_details"] = "Password: private-example"
    result = prepare_user_story(UserStoryPreparationInput.model_validate(values))

    assert result["draft"] is None
    assert "sensitive_content" in {item["field"] for item in result["missing_required"]}


@pytest.mark.parametrize(
    ("fragment", "code"),
    [
        ("![Screenshot](https://example.test/a.png)", "embedded_image"),
        ("[Related image](javascript:alert(1))", "invalid_associated_link"),
        ("**Password:** private-example", "possible_secret"),
        ("{ROLE}", "unresolved_placeholders"),
    ],
)
def test_validation_rejects_unsafe_content(fragment: str, code: str) -> None:
    draft = prepare_user_story(complete_request())["draft"] + "\n\n" + fragment
    result = validate_user_story(draft)
    assert code in {item["code"] for item in result["formatting_problems"]}


def test_persistence_guard_rejects_credentials_and_visible_images() -> None:
    with pytest.raises(InputValidationError, match="credential"):
        enforce_story_content_safety("Password: private-example")
    with pytest.raises(InputValidationError, match="Embedded images"):
        enforce_story_content_safety("![Screenshot](https://example.test/a.png)")


def test_validation_reports_empty_sections_and_checked_definition_of_done() -> None:
    draft = prepare_user_story(complete_request())["draft"]
    draft = draft.replace(
        "## 🛠️ Technical details"
        if "## 🛠️ Technical details" in draft
        else "## 📋✅ Acceptance criteria",
        "## 🛠️ Technical details\n\n## 📋✅ Acceptance criteria",
    ).replace(
        "- [ ] Document code and clarify important decisions.",
        "- [x] Document code and clarify important decisions.",
    )
    result = validate_user_story(draft)

    assert "empty_section" in {item["code"] for item in result["formatting_problems"]}
    assert "completed_definition_of_done" in {item["code"] for item in result["warnings"]}


def test_public_story_template_validates_when_completed() -> None:
    template = prompt_registry.details("write_user_story")["template"]
    draft = re.sub(r"\{[^{}]+}", "confirmed example", template)
    assert validate_user_story(draft)["ready"] is True


def test_legacy_story_and_its_link_semantics_are_preserved() -> None:
    draft = """## Historia de usuario

Como usuario
quiero abrir el reporte
para conservar una copia.

## Requerimientos funcionales

1. El usuario puede descargar el reporte.
[Imagen asociada](https://example.test/report.png)

## Criterios de aceptación

### Escenario 01: Descargar el reporte

**Given** el reporte está disponible
**When** el usuario solicita la descarga
**Then** se entrega el reporte

## Definición de hecho

- [ ] Verificar la descarga
"""
    assert validate_user_story(draft)["ready"] is True
    with pytest.raises(InputValidationError, match="valid HTTP"):
        enforce_story_content_safety(draft.replace("https://example.test/report.png", "report.png"))
