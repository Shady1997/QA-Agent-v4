"""Prompt registry resolution + listing (falls back to base name)."""
from app.prompts_engine.registry import PromptRegistry


def test_get_default_prompt_loads():
    spec = PromptRegistry.get("requirement_analyst")
    assert hasattr(spec, "render")


def test_versioned_falls_back_to_base():
    # No v2 file exists → should fall back to the base prompt, not crash.
    spec = PromptRegistry.get("requirement_analyst", version="v2")
    assert hasattr(spec, "render")


def test_list_includes_known_prompts():
    names = PromptRegistry.list()
    assert "requirement_analyst" in names and "generate_testcases" in names
