import asyncio
from types import SimpleNamespace
from pathlib import Path

from typer.testing import CliRunner

from shiori.cli.commands import app as cli
from shiori.tui import app as tui_module
from shiori.tui.app import ShioriApp
from shiori.tui.intro import STROKES, braille_frame, intro_text
from shiori.tui import preferences


def test_calligraphy_has_ten_progressive_strokes():
    assert len(STROKES) == 10
    assert braille_frame(0) != braille_frame(0.5)
    assert braille_frame(0.5) != braille_frame(10)


def test_identity_copy_reveals_in_order_after_writing():
    writing = intro_text(2.5, "write")
    held = intro_text(10, "hold")
    name = intro_text(10, "name")
    tagline = intro_text(10, "tagline")
    credit = intro_text(10, "credit")
    assert "SHIORI" not in writing and "SHIORI" not in held
    assert "SHIORI" in name and "Your thoughts" not in name
    assert "Your thoughts" in tagline and "An open-source" not in tagline
    assert "An open-source project by Ankush Thakur" in credit


def test_config_can_disable_animation(tmp_path, monkeypatch):
    config = tmp_path / "config.toml"
    config.write_text("[ui]\nanimation = false\n", encoding="utf-8")
    monkeypatch.setattr(preferences, "config_path", lambda: config)
    assert preferences.animation_enabled() is False
    config.write_text("[ui]\nanimation = true\n", encoding="utf-8")
    assert preferences.animation_enabled() is True
    config.write_text('ui = "invalid"\n', encoding="utf-8")
    assert preferences.animation_enabled() is False


def test_environment_can_disable_animation(monkeypatch):
    monkeypatch.setattr(preferences, "config_path", lambda: Path("/missing/shiori.toml"))
    monkeypatch.setenv("SHIORI_NO_ANIMATION", "1")
    assert preferences.animation_enabled() is False


def test_unsupported_terminal_skips_animation(monkeypatch):
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.setattr(preferences.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(preferences.sys, "stdout", SimpleNamespace(isatty=lambda: True, encoding="utf-8"))
    assert preferences.terminal_supports_animation() is False


def test_non_tty_launch_never_starts_tui_or_creates_database(tmp_path):
    db_path = tmp_path / "never-created.db"
    result = CliRunner().invoke(cli, ["--db", str(db_path)])
    assert result.exit_code != 0
    assert "requires a terminal" in result.output
    assert not db_path.exists()


def test_edit_without_terminal_does_not_create_database(tmp_path):
    db_path = tmp_path / "never-created.db"
    result = CliRunner().invoke(cli, ["edit", "missing-note", "--db", str(db_path)])
    assert result.exit_code != 0
    assert not db_path.exists()


def test_animation_launch_gates_and_disable_options(db, monkeypatch):
    monkeypatch.setattr(tui_module, "terminal_supports_animation", lambda: True)
    enabled = ShioriApp(database_path=db.path)
    assert enabled._can_show_intro(headless=False, size=None)
    assert not enabled._can_show_intro(headless=True, size=None)
    assert not enabled._can_show_intro(headless=False, size=(100, 32))
    assert not ShioriApp(database_path=db.path, no_animation=True)._intro_requested
    monkeypatch.setattr(tui_module, "animation_enabled", lambda: False)
    assert not ShioriApp(database_path=db.path)._intro_requested


def test_skip_key_removes_intro_and_returns_focus_to_workspace(db):
    async def exercise():
        instance = ShioriApp(database_path=db.path)
        instance._show_intro = True
        async with instance.run_test(size=(100, 32)) as pilot:
            await pilot.press("space")
            await pilot.pause()
            assert not instance._show_intro
            assert not instance.query("#calligraphy-intro")
            assert instance.focused.id == "explorer"

    asyncio.run(exercise())


def test_completed_intro_hands_off_to_workspace(db):
    async def exercise():
        instance = ShioriApp(database_path=db.path)
        instance._show_intro = True
        async with instance.run_test(size=(100, 32)) as pilot:
            instance._intro_progress = float(len(STROKES))
            instance._intro_elapsed = 3.0
            instance._advance_intro()
            await pilot.pause()
            assert not instance._show_intro
            assert not instance.query("#calligraphy-intro")
            assert instance.query_one("#explorer")

    asyncio.run(exercise())


def test_global_no_animation_option_does_not_affect_cli_commands(db):
    runner = CliRunner()
    version = runner.invoke(cli, ["--no-animation", "--version"])
    assert version.exit_code == 0
    created = runner.invoke(cli, ["--no-animation", "add", "Still works", "--db", str(db.path)])
    assert created.exit_code == 0, created.output
    assert "Still works" in created.output
