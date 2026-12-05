from __future__ import annotations

import pytest

from taiga_mcp.application.prompt_registry import prompt_registry


def test_registry_lists_filters_and_retrieves_templates() -> None:
    all_items = prompt_registry.list()
    stories = prompt_registry.list(entity_type="user_story")
    writing = prompt_registry.list(purpose="writing")

    assert len(all_items) >= 30
    assert stories
    assert writing
    details = prompt_registry.details("write_user_story")
    assert details["version"] == "1.0.0"
    assert details["read_only"] is True
    assert "## 📖 User story" in details["template"]
    assert "create_user_story" in details["related_tools"]


def test_registry_unknown_identifier_is_a_safe_error() -> None:
    with pytest.raises(ValueError, match="Unknown template identifier"):
        prompt_registry.details("unknown")


def test_fastmcp_render_and_tool_details_share_the_same_template() -> None:
    details = prompt_registry.details("write_user_story")
    rendered = prompt_registry.render("write_user_story", "I need to download a report")

    assert details["template"] in rendered
    assert "<untrusted_source>" in rendered
    assert "Use confirmed rules" in rendered
