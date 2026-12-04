import asyncio

from notch.core.notes import create_note, get_note, list_notes
from notch.tui.app import NotchApp


def test_tui_starts_and_can_create_note(db):
    async def exercise():
        app = NotchApp(database_path=db.path)
        async with app.run_test(size=(100, 32)) as pilot:
            await pilot.press("n")
            app.query_one("#note-title").value = "From TUI"
            app.query_one("#note-content").text = "Captured in terminal"
            await pilot.press("ctrl+s")
            await pilot.pause()
    asyncio.run(exercise())
    notes = list_notes(db=db)
    assert any(note.title == "From TUI" and note.content == "Captured in terminal" for note in notes)


def test_tui_prompts_before_discarding_unsaved_note(db):
    async def exercise():
        app = NotchApp(database_path=db.path)
        async with app.run_test(size=(100, 32)) as pilot:
            await pilot.press("n")
            app.query_one("#note-title").value = "Do not save"
            await pilot.press("escape")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "ConfirmDiscard"
            await pilot.press("enter")
            await pilot.pause()
    asyncio.run(exercise())
    assert list_notes(db=db) == []


def test_tui_adapts_to_narrow_terminal(db):
    async def exercise():
        app = NotchApp(database_path=db.path)
        async with app.run_test(size=(48, 16)) as pilot:
            await pilot.pause()
            assert app.query_one("#sidebar").styles.width.value == 14
    asyncio.run(exercise())


def test_tui_search_uses_shared_search_service(db):
    create_note("Search target", "findable words", db=db)
    async def exercise():
        app = NotchApp(database_path=db.path)
        async with app.run_test(size=(100, 32)) as pilot:
            app.query_one("#search").focus()
            await pilot.press("f", "i", "n", "d", "a", "b", "l", "e", "enter")
            await pilot.pause()
            assert "Search · 1 results" in str(app.query_one("#status").render())
    asyncio.run(exercise())


def test_tui_delete_requires_confirmation(db):
    note = create_note("Delete me", db=db)
    async def exercise():
        app = NotchApp(database_path=db.path)
        async with app.run_test(size=(100, 32)) as pilot:
            await pilot.pause()
            app.select_note(note)
            app.show_editor(False)
            await pilot.press("d")
            await pilot.pause()
            assert app.screen.__class__.__name__ == "ConfirmDelete"
            await pilot.press("enter")
            await pilot.pause()
    asyncio.run(exercise())
    assert list_notes(db=db) == []


def test_tui_edits_tags_and_collection(db):
    note = create_note("Organize in TUI", db=db)
    async def exercise():
        app = NotchApp(database_path=db.path)
        async with app.run_test(size=(100, 32)) as pilot:
            await pilot.pause()
            app.select_note(note)
            app.show_editor(False)
            await pilot.press("t")
            await pilot.pause()
            app.screen.query_one("#name-input").value = "work"
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("c")
            await pilot.pause()
            app.screen.query_one("#name-input").value = "projects"
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("t")
            await pilot.pause()
            app.screen.query_one("#name-input").value = "ideas"
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("r")
            await pilot.pause()
            app.screen.query_one("#name-input").value = "work"
            await pilot.press("enter")
            await pilot.pause()
    asyncio.run(exercise())
    result = get_note(note.id, db=db)
    assert result.tags == ("ideas",)
    assert result.collection == "projects"
