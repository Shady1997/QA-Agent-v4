"""Document converter: txt + markdown passthrough (pure file ops)."""
from pathlib import Path
from app.converters.convert_to_md import _convert_txt, _convert_md_passthrough


def test_convert_txt(tmp_path):
    f = tmp_path / "a.txt"; f.write_text("hello world")
    assert "hello world" in _convert_txt(f)


def test_md_passthrough(tmp_path):
    f = tmp_path / "a.md"; f.write_text("# Title\n\nbody")
    out = _convert_md_passthrough(f)
    assert "# Title" in out and "body" in out
