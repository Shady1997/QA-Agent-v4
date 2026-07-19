"""fetch_story acceptance-criteria extraction from a description body."""
from app.nodes.fetch_story import _extract_ac_from_description


def test_extracts_ac_block():
    desc = "As a user I want to log in.\nAcceptance Criteria:\n- valid creds pass\n- invalid blocked"
    ac = _extract_ac_from_description(desc)
    assert "valid creds" in ac and "invalid blocked" in ac


def test_no_ac_returns_empty():
    assert _extract_ac_from_description("just a plain description") == ""
    assert _extract_ac_from_description("") == ""
