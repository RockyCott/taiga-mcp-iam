"""Deterministic user story drafting and validation without persistence."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from taiga_mcp.domain.exceptions import InputValidationError
from taiga_mcp.schemas.models import UserStoryPreparationInput

_SECTION_ORDER = (
    "user story",
    "supplementary information",
    "non-functional requirements",
    "functional requirements",
    "technical details",
    "data model",
    "acceptance criteria",
    "definition of done",
)
_LEGACY_HEADINGS = {
    "historia de usuario": "user story",
    "información complementaria": "supplementary information",
    "requerimientos no funcionales": "non-functional requirements",
    "requerimientos funcionales": "functional requirements",
    "detalles técnicos": "technical details",
    "modelo de datos": "data model",
    "criterios de aceptación": "acceptance criteria",
    "definición de hecho": "definition of done",
}
_REQUIRED_SECTIONS = (
    "user story",
    "functional requirements",
    "acceptance criteria",
    "definition of done",
)
_PLACEHOLDER = re.compile(
    r"\{[^{}]+\}|URL_(?:FOR|DE)_[A-Z_]+|missing_information|información_faltante",
    re.IGNORECASE,
)
_HEADING = re.compile(r"^##\s+(?:[^\w\s]+\s*)?(.+?)\s*$", re.MULTILINE)
_URL_LINK = re.compile(
    r"\[(Related image|Related file|Imagen asociada|Archivo asociad[oa])\]\(([^)]+)\)",
    re.IGNORECASE,
)
_SECRET = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(contraseña|password|token|access[_ -]?token|secret)(?:\*\*)?\s*:\s*\S+"
)


def _valid_http_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc) and not parsed.username


def _definition_of_done() -> str:
    return """## 📋✅ Definition of done

- [ ] Document code and clarify important decisions.
- [ ] Run and pass relevant unit tests.
- [ ] Resolve issues found during development and testing.
- [ ] Meet the functional requirements.
- [ ] Meet the non-functional requirements.
- [ ] Meet the acceptance criteria.
- [ ] Complete related tasks."""


def prepare_user_story(request: UserStoryPreparationInput) -> dict[str, Any]:
    """Classify inputs and build a draft when the required facts are available."""

    essential = {
        "subject": request.subject,
        "role": request.role,
        "objective": request.objective,
        "benefit": request.benefit,
    }
    questions = {
        "subject": "What is the short, specific title of this story?",
        "role": "Which role will use this capability?",
        "objective": "What should the user be able to achieve?",
        "benefit": "What business outcome or benefit is expected?",
    }
    missing_required = [
        {"field": field, "question": questions[field]}
        for field, value in essential.items()
        if not value or not value.strip()
    ]
    missing_optional: list[str] = []
    if not request.functional_requirements:
        missing_optional.append("functional_requirements")
    if not request.acceptance_scenarios:
        missing_optional.append("acceptance_scenarios")
    for field in ("image_url", "file_url"):
        value = getattr(request, field)
        if value and not _valid_http_url(value):
            missing_required.append(
                {"field": field, "question": f"What is the valid HTTP(S) URL for {field}?"}
            )
    source = request.source.casefold()
    if not request.image_url and any(
        term in source for term in ("image", "screenshot", "mockup", "imagen", "captura")
    ):
        missing_required.append(
            {
                "field": "image_url",
                "question": "What is the accessible HTTP(S) URL for the image or mockup?",
            }
        )
    if not request.file_url and any(
        term in source
        for term in (
            "attachment",
            "attached file",
            "related file",
            "archivo adjunto",
            "archivo asociado",
        )
    ):
        missing_required.append(
            {
                "field": "file_url",
                "question": "What is the accessible HTTP(S) URL for the related file?",
            }
        )

    draft: str | None = None
    if not missing_required:
        sections = [
            "## 📖 User story",
            "",
            f"As {request.role}",
            f"I want to {request.objective}",
            f"so that {request.benefit}.",
        ]
        safe_info = {
            key: value
            for key, value in request.complementary_information.items()
            if value.strip()
            and not any(
                term in key.casefold()
                for term in ("password", "contraseña", "token", "secret", "credential")
            )
        }
        if safe_info:
            sections.extend(["", "## 📄 Supplementary information", ""])
            sections.extend(f"- **{key}:** {value}" for key, value in safe_info.items())
        if request.non_functional_requirements:
            sections.extend(["", "## 🧩 Non-functional requirements", ""])
            sections.extend(
                f"- **{key}:** {value}"
                for key, value in request.non_functional_requirements.items()
                if value.strip()
            )
        sections.extend(["", "## ⚙️ Functional requirements", ""])
        if request.functional_requirements:
            sections.extend(
                f"{index}. {value.rstrip('.')}."
                for index, value in enumerate(request.functional_requirements, 1)
            )
        else:
            sections.append("_Pending confirmation of verifiable functional behavior._")
        if request.image_url:
            sections.extend(["", f"[Related image]({request.image_url})"])
        if request.technical_details:
            sections.extend(["", "## 🛠️ Technical details", "", request.technical_details])
        if request.data_model:
            sections.extend(["", "## 📋 Data model", "", request.data_model])
            if request.file_url:
                sections.extend(["", f"[Related file]({request.file_url})"])
        sections.extend(["", "## 📋✅ Acceptance criteria", ""])
        if request.acceptance_scenarios:
            for index, scenario in enumerate(request.acceptance_scenarios, 1):
                sections.extend(
                    [
                        f"### Scenario {index:02d}: {scenario.name}",
                        "",
                        f"**Given** {scenario.given}",
                        f"**When** {scenario.when}",
                        f"**Then** {scenario.then}",
                        "",
                    ]
                )
        else:
            sections.append("_Pending confirmation of observable acceptance scenarios._")
        sections.extend(["", _definition_of_done()])
        draft = "\n".join(sections).strip()
        try:
            enforce_story_content_safety(draft)
        except InputValidationError:
            missing_required.append(
                {
                    "field": "sensitive_content",
                    "question": "Remove credentials, secrets, placeholders or embedded images before preparing the story.",
                }
            )
            draft = None

    known = {
        key: value
        for key, value in {
            "subject": request.subject,
            "role": request.role,
            "objective": request.objective,
            "benefit": request.benefit,
            "functional_requirements": request.functional_requirements,
            "acceptance_scenarios": [item.model_dump() for item in request.acceptance_scenarios],
        }.items()
        if value
    }
    return {
        "ready": not missing_required
        and bool(request.functional_requirements)
        and bool(request.acceptance_scenarios),
        "ready_for_draft": not missing_required,
        "persisted": False,
        "known_information": known,
        "missing_required": missing_required,
        "missing_optional": missing_optional,
        "clarification_questions": [item["question"] for item in missing_required],
        "assumptions_requiring_confirmation": [],
        "draft": draft,
        "next_step": "Validate the draft and obtain confirmation before creating it in Taiga."
        if draft
        else "Ask for the missing essential information together.",
    }


def validate_user_story(description: str, subject: str | None = None) -> dict[str, Any]:
    """Check structure, safety and syntax. Domain review remains a separate step."""

    normalized = description.casefold().replace("**", "")
    heading_matches = list(_HEADING.finditer(description))
    headings = [match.group(1).strip().casefold() for match in heading_matches]
    present = [
        section
        for heading in headings
        if (section := _LEGACY_HEADINGS.get(heading, heading)) in _SECTION_ORDER
    ]
    missing = [section for section in _REQUIRED_SECTIONS if section not in present]
    errors: list[dict[str, str]] = [
        {
            "code": "missing_section",
            "section": section,
            "message": f"Missing required section: {section}.",
        }
        for section in missing
    ]
    warnings: list[dict[str, str]] = []

    positions = [_SECTION_ORDER.index(section) for section in present]
    if positions != sorted(positions):
        errors.append(
            {
                "code": "section_order",
                "message": "Applicable sections are out of template order.",
            }
        )
    for index, match in enumerate(heading_matches):
        end = (
            heading_matches[index + 1].start()
            if index + 1 < len(heading_matches)
            else len(description)
        )
        if not description[match.end() : end].strip():
            errors.append(
                {
                    "code": "empty_section",
                    "message": f"The section '{match.group(1).strip()}' is empty.",
                }
            )
    placeholders = sorted(set(_PLACEHOLDER.findall(description)))
    if placeholders:
        errors.append(
            {
                "code": "unresolved_placeholders",
                "message": "The content contains unresolved placeholders.",
            }
        )
    if re.search(r"!\[[^]]*\]\([^)]+\)", description):
        errors.append(
            {
                "code": "embedded_image",
                "message": "Embedded images are blocked. Use [Related image](URL).",
            }
        )
    invalid_links = [url for _, url in _URL_LINK.findall(description) if not _valid_http_url(url)]
    if invalid_links:
        errors.append(
            {
                "code": "invalid_associated_link",
                "message": "An image or file link lacks a valid HTTP(S) URL.",
            }
        )
    if _SECRET.search(description):
        errors.append(
            {
                "code": "possible_secret",
                "message": "The content may contain a credential or secret.",
            }
        )
    narrative = (
        ("como ", "quiero ", "para ")
        if "historia de usuario" in headings
        else ("as ", "i want to ", "so that ")
    )
    for part in narrative:
        if part not in normalized:
            errors.append(
                {
                    "code": "incomplete_narrative",
                    "message": f"The narrative component '{part.strip()}' is missing.",
                }
            )
    if "functional requirements" in present and not re.search(r"(?m)^\s*\d+\.\s+\S", description):
        errors.append(
            {
                "code": "functional_requirements",
                "message": "Functional requirements must include a numbered, verifiable list.",
            }
        )
    scenario_count = len(re.findall(r"(?im)^###\s+(?:scenario|escenario)\s+\d+", description))
    for keyword in ("given", "when", "then"):
        count = len(re.findall(rf"(?im)^(?:\s*[-*]\s+)?\*\*{keyword}\*\*\s+\S", description))
        if scenario_count == 0 or count != scenario_count:
            errors.append(
                {
                    "code": "acceptance_format",
                    "message": f"Each scenario must contain exactly one {keyword.title()} statement.",
                }
            )
    if subject and len(subject.strip()) < 5:
        warnings.append(
            {
                "code": "short_subject",
                "message": "The title is too short to describe a specific capability.",
            }
        )
    if re.search(r"(?m)^\s*-\s*\[[xX]\]", description):
        warnings.append(
            {
                "code": "completed_definition_of_done",
                "message": "The definition of done has checked items. Verify evidence before treating them as complete.",
            }
        )
    warnings.append(
        {
            "code": "semantic_review_required",
            "message": "Review business coherence, scope and any unsupported assumptions.",
        }
    )
    return {
        "ready": not errors,
        "valid_sections": present,
        "missing_mandatory_sections": missing,
        "formatting_problems": errors,
        "unsupported_assumptions": [],
        "warnings": warnings,
        "suggested_corrections": [item["message"] for item in errors],
        "persisted": False,
    }


def enforce_story_content_safety(description: str) -> None:
    """Block obvious unsafe content while preserving the legacy write interface."""

    critical: list[str] = []
    if _PLACEHOLDER.search(description):
        critical.append("The story contains unresolved placeholders.")
    if re.search(r"!\[[^]]*\]\([^)]+\)", description):
        critical.append("Embedded images are blocked. Use [Related image](URL).")
    if any(not _valid_http_url(url) for _, url in _URL_LINK.findall(description)):
        critical.append("Related links must use a valid HTTP(S) URL.")
    if _SECRET.search(description):
        critical.append("The story may contain a credential or secret.")
    if critical:
        raise InputValidationError(" ".join(critical))
