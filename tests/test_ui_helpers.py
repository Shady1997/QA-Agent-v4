"""UI helpers: prompt default + color wrappers + status smoke."""
import builtins
import app.ui as ui


def test_ask_returns_default_on_blank(monkeypatch):
    monkeypatch.setattr(builtins, "input", lambda *_: "")
    assert ui._ask("q ", default="D") == "D"


def test_ask_strips(monkeypatch):
    monkeypatch.setattr(builtins, "input", lambda *_: "  hi  ")
    assert ui._ask("q ") == "hi"


def test_color_helpers_no_color(monkeypatch):
    monkeypatch.setattr(ui, "_USE_COLOR", False)
    assert ui.bold("x") == "x" and ui.green("x") == "x"


def test_status_runs(capsys):
    ui._status()                      # should not raise
    assert "status" in capsys.readouterr().out.lower()
