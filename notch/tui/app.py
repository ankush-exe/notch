"""Keyboard-first Textual interface for NOTCH."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Header, Input, Label, ListItem, ListView, Static, TextArea

from notch.core.notes import create_note, delete_note, edit_note, get_note, list_notes, set_pinned
from notch.core.organization import add_tag, list_collections, list_tags, remove_tag, set_collection
from notch.core.search import search_notes
from notch.db.database import Database, get_database
from notch.models import Note


class ConfirmDelete(ModalScreen[bool]):
    CSS = """
    ConfirmDelete { align: center middle; }
    #confirm-box { width: 60; height: auto; padding: 1 2; border: round $accent; background: $surface; }
    #confirm-box Button { margin: 1 1 0 0; }
    """

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-box"):
            yield Label(f"Delete '{self.title}'? This cannot be undone.")
            with Horizontal():
                yield Button("Delete", variant="error", id="confirm-delete")
                yield Button("Cancel", id="cancel-delete")

    @on(Button.Pressed)
    def pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm-delete")


class ConfirmDiscard(ModalScreen[bool]):
    CSS = ConfirmDelete.CSS

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-box"):
            yield Label("Discard unsaved changes?")
            with Horizontal():
                yield Button("Discard", variant="error", id="confirm-discard")
                yield Button("Keep editing", id="keep-editing")

    @on(Button.Pressed)
    def pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm-discard")


class NamePrompt(ModalScreen[str | None]):
    CSS = """
    NamePrompt { align: center middle; }
    #prompt-box { width: 64; height: auto; padding: 1 2; border: round $accent; background: $surface; }
    #prompt-box Input { margin: 1 0; }
    #prompt-box Button { margin: 0 1 0 0; }
    """

    def __init__(self, prompt: str, placeholder: str) -> None:
        super().__init__()
        self.prompt = prompt
        self.placeholder = placeholder

    def compose(self) -> ComposeResult:
        with Vertical(id="prompt-box"):
            yield Label(self.prompt)
            yield Input(placeholder=self.placeholder, id="name-input")
            with Horizontal():
                yield Button("Save", variant="primary", id="save-name")
                yield Button("Cancel", id="cancel-name")

    def on_mount(self) -> None:
        self.query_one("#name-input", Input).focus()

    @on(Input.Submitted, "#name-input")
    def submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value)

    @on(Button.Pressed)
    def pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save-name":
            self.dismiss(self.query_one("#name-input", Input).value)
        else:
            self.dismiss(None)


class NotchApp(App[None]):
    TITLE = "NOTCH"
    SUB_TITLE = "Capture. Organize. Retrieve."
    CSS = """
    Screen { background: #111318; color: #e6e7ec; }
    #layout { height: 1fr; }
    #sidebar { width: 28; min-width: 20; border-right: solid #343946; padding: 1; }
    #sidebar-title { color: #e8a5be; text-style: bold; padding: 0 0 1 1; }
    #section-list { height: 1fr; }
    #main { width: 1fr; padding: 1 2; }
    #search { dock: top; margin-bottom: 1; }
    #note-list { height: 1fr; border: round #343946; }
    #editor { height: 1fr; }
    #note-title { margin-bottom: 1; text-style: bold; }
    #note-metadata { height: auto; color: #a9afbd; padding: 0 1; }
    #note-content { height: 1fr; border: round #343946; }
    #status { height: 1; dock: bottom; color: #e8a5be; background: #191c22; padding: 0 1; }
    Footer { background: #191c22; }
    """
    BINDINGS = [
        Binding("n", "new_note", "New", show=True),
        Binding("e", "edit_note", "Edit", show=True),
        Binding("d", "delete_note", "Delete", show=True),
        Binding("p", "toggle_pin", "Pin", show=True),
        Binding("slash", "focus_search", "Search", show=True),
        Binding("escape", "cancel_or_back", "Back", show=True),
        Binding("q", "quit", "Quit", show=True),
        Binding("ctrl+s", "save", "Save", show=True),
        Binding("j", "move_down", "Down", show=False),
        Binding("k", "move_up", "Up", show=False),
        Binding("t", "add_tag", "Add tag", show=True),
        Binding("r", "remove_tag", "Remove tag", show=False),
        Binding("c", "set_collection", "Collection", show=True),
    ]

    def __init__(self, database_path: str | Path | None = None, initial_note_id: str | None = None, start_editing: bool = False) -> None:
        super().__init__()
        self.database: Database = get_database(database_path)
        self.initial_note_id = initial_note_id
        self.start_editing = start_editing
        self.section = "all"
        self.selected: Note | None = None
        self.editing = False
        self.dirty = False
        self.searching = False
        self.filter_tag: str | None = None
        self.filter_collection: str | None = None
        self.sidebar_filters: dict[str, tuple[str, str]] = {}

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="layout"):
            with Vertical(id="sidebar"):
                yield Static("NOTCH  /  NOTES", id="sidebar-title")
                yield ListView(
                    ListItem(Label("All notes"), id="section-all"),
                    ListItem(Label("Recent"), id="section-recent"),
                    ListItem(Label("Pinned"), id="section-pinned"),
                    id="section-list",
                )
            with Vertical(id="main"):
                yield Input(placeholder="Search notes… (Enter to search)", id="search")
                yield ListView(id="note-list")
                with Vertical(id="editor"):
                    yield Input(placeholder="Note title", id="note-title")
                    yield Static("", id="note-metadata")
                    yield Static("Write in Markdown…", id="content-placeholder")
                    yield TextArea(id="note-content", soft_wrap=True)
        yield Static("All notes · Ready", id="status")
        yield Footer()

    async def on_mount(self) -> None:
        self.query_one("#editor").display = False
        await self.refresh_organization()
        await self.refresh_notes()
        if self.initial_note_id:
            try:
                self.select_note(get_note(self.initial_note_id, db=self.database))
                self.show_editor(self.start_editing)
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)

    def on_resize(self, event: events.Resize) -> None:
        if self.is_mounted:
            sidebar = self.query_one("#sidebar")
            if event.size.width < 56:
                sidebar.styles.width = 14
                sidebar.styles.min_width = 10
            elif event.size.width < 80:
                sidebar.styles.width = 20
                sidebar.styles.min_width = 14
            else:
                sidebar.styles.width = 28
                sidebar.styles.min_width = 20

    async def refresh_organization(self) -> None:
        tags = list_tags(db=self.database)
        collections = list_collections(db=self.database)
        view = self.query_one("#section-list", ListView)
        await view.clear()
        items = [ListItem(Label("All notes"), id="section-all"), ListItem(Label("Recent"), id="section-recent"), ListItem(Label("Pinned"), id="section-pinned")]
        self.sidebar_filters.clear()
        for index, name in enumerate(collections):
            item_id = f"collection-{index}"
            self.sidebar_filters[item_id] = ("collection", name)
            items.append(ListItem(Label("Collection · " + name), id=item_id))
        for index, name in enumerate(tags):
            item_id = f"tag-{index}"
            self.sidebar_filters[item_id] = ("tag", name)
            items.append(ListItem(Label("#" + name), id=item_id))
        await view.extend(items)

    async def refresh_notes(self, notes: list[Note] | None = None) -> None:
        if notes is None:
            notes = list_notes(db=self.database, section=self.section, tag=self.filter_tag, collection=self.filter_collection)
        view = self.query_one("#note-list", ListView)
        await view.clear()
        items = [ListItem(Label(("◆ " if n.pinned_at else "") + n.title), id="note-" + n.id) for n in notes]
        if not items:
            items = [ListItem(Label("No notes here yet. Press n to capture one."), id="empty-state")]
        await view.extend(items)
        self.query_one("#status", Static).update(f"{self.section.title()} · {len(notes)} notes · {self._save_text()}")

    def _save_text(self) -> str:
        return "Unsaved changes" if self.dirty else "Saved"

    def _show_error(self, error: Exception) -> None:
        self.notify(str(error), severity="error")

    def _mark_dirty(self) -> None:
        self.dirty = True
        self.query_one("#status", Static).update("Editing · Unsaved changes · Ctrl+S save · Esc cancel")

    def select_note(self, note: Note) -> None:
        self.selected = note
        self.query_one("#note-title", Input).value = note.title
        self.query_one("#note-content", TextArea).text = note.content
        self.query_one("#content-placeholder").display = not bool(note.content)
        details = []
        details.append("Tags: " + (", ".join(note.tags) or "none"))
        details.append("Collection: " + (note.collection or "none"))
        self.query_one("#note-metadata", Static).update(" · ".join(details))

    def show_editor(self, editing: bool = False) -> None:
        self.query_one("#note-list").display = False
        self.query_one("#editor").display = True
        self.editing = editing
        self.query_one("#note-title", Input).disabled = not editing
        self.query_one("#note-content", TextArea).read_only = not editing
        if editing:
            self.query_one("#note-title", Input).focus()
        self.query_one("#status", Static).update("Editing · Ctrl+S save · Esc cancel" if editing else "Viewing note · e edit · Esc back")

    async def save_editor(self) -> None:
        title = self.query_one("#note-title", Input).value
        content = self.query_one("#note-content", TextArea).text
        try:
            if self.selected is None:
                self.selected = create_note(title, content, db=self.database)
            else:
                self.selected = edit_note(self.selected.id, title=title, content=content, db=self.database)
            self.dirty = False
            self.editing = False
            await self.refresh_notes()
            await self.refresh_organization()
            self.show_editor(False)
            self.query_one("#status", Static).update("Saved")
        except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
            self._show_error(exc)

    @on(ListView.Selected)
    async def list_selected(self, event: ListView.Selected) -> None:
        item_id = event.item.id or ""
        if item_id.startswith("section-"):
            self.selected = None
            self.section = item_id.removeprefix("section-")
            self.filter_tag = None
            self.filter_collection = None
            await self.refresh_notes()
        elif item_id in self.sidebar_filters:
            self.selected = None
            kind, value = self.sidebar_filters[item_id]
            self.filter_tag = value if kind == "tag" else None
            self.filter_collection = value if kind == "collection" else None
            await self.refresh_notes()
        elif item_id.startswith("note-"):
            try:
                self.select_note(get_note(item_id.removeprefix("note-"), db=self.database))
                self.show_editor(False)
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)

    @on(ListView.Highlighted)
    def list_highlighted(self, event: ListView.Highlighted) -> None:
        if event.list_view.id == "section-list":
            self.selected = None
            return
        if event.item is None:
            self.selected = None
            return
        item_id = event.item.id or ""
        if item_id.startswith("note-"):
            try:
                self.selected = get_note(item_id.removeprefix("note-"), db=self.database)
            except (ValueError, OSError, RuntimeError, sqlite3.Error):
                self.selected = None

    @on(Input.Submitted, "#search")
    async def search_submitted(self, event: Input.Submitted) -> None:
        try:
            results = search_notes(event.value, db=self.database)
            self.searching = True
            await self.refresh_notes(results)
            self.query_one("#note-list", ListView).focus()
            self.query_one("#status", Static).update(f"Search · {len(results)} results")
        except ValueError as exc:
            self.notify(str(exc), severity="warning")
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            self._show_error(exc)

    @on(Input.Changed, "#note-title")
    def title_changed(self) -> None:
        if self.editing:
            self._mark_dirty()

    @on(TextArea.Changed)
    def content_changed(self) -> None:
        self.query_one("#content-placeholder").display = not bool(self.query_one("#note-content", TextArea).text)
        if self.editing:
            self._mark_dirty()

    def action_focus_search(self) -> None:
        self.query_one("#search", Input).focus()

    def action_new_note(self) -> None:
        if self.editing:
            return
        self.selected = None
        self.dirty = False
        self.query_one("#note-title", Input).value = ""
        self.query_one("#note-content", TextArea).text = ""
        self.query_one("#content-placeholder").display = True
        self.query_one("#note-metadata", Static).update("Tags: none · Collection: none")
        self.show_editor(True)

    def action_edit_note(self) -> None:
        if self.selected:
            self.show_editor(True)

    def action_save(self) -> None:
        if self.editing:
            self.run_worker(self.save_editor(), exclusive=True)

    def action_cancel_or_back(self) -> None:
        if self.editing:
            if self.dirty:
                self.push_screen(ConfirmDiscard(), self._discard_confirmed)
                return
            self._leave_editor()
        elif self.selected:
            self.selected = None
            self.query_one("#editor").display = False
            self.query_one("#note-list").display = True
            self.run_worker(self.refresh_notes(), exclusive=True)
        elif self.searching:
            self.searching = False
            self.query_one("#search", Input).value = ""
            self.run_worker(self.refresh_notes(), exclusive=True)

    def _leave_editor(self) -> None:
        if self.selected is None:
            self.query_one("#editor").display = False
            self.query_one("#note-list").display = True
        else:
            try:
                self.select_note(get_note(self.selected.id, db=self.database))
                self.show_editor(False)
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)

    def _discard_confirmed(self, confirmed: bool | None) -> None:
        if confirmed:
            self.editing = False
            self.dirty = False
            self._leave_editor()

    def action_move_down(self) -> None:
        if isinstance(self.focused, ListView):
            self.focused.action_cursor_down()

    def action_move_up(self) -> None:
        if isinstance(self.focused, ListView):
            self.focused.action_cursor_up()

    def action_add_tag(self) -> None:
        if self.selected and not self.editing:
            self.push_screen(NamePrompt("Add a tag", "Tag name"), self._tag_entered)

    def _tag_entered(self, name: str | None) -> None:
        if name and self.selected:
            try:
                self.selected = add_tag(self.selected.id, name, db=self.database)
                self.select_note(self.selected)
                self.run_worker(self.refresh_notes(), exclusive=True)
                self.run_worker(self.refresh_organization(), group="organization", exclusive=True)
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)

    def action_remove_tag(self) -> None:
        if self.selected and self.selected.tags and not self.editing:
            self.push_screen(NamePrompt("Remove a tag", "Existing tag name"), self._tag_removed)

    def _tag_removed(self, name: str | None) -> None:
        if name and self.selected:
            try:
                self.selected = remove_tag(self.selected.id, name, db=self.database)
                self.select_note(self.selected)
                self.run_worker(self.refresh_notes(), exclusive=True)
                self.run_worker(self.refresh_organization(), group="organization", exclusive=True)
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)

    def action_set_collection(self) -> None:
        if self.selected and not self.editing:
            self.push_screen(NamePrompt("Set collection (blank clears it)", "Collection name"), self._collection_entered)

    def _collection_entered(self, name: str | None) -> None:
        if name is not None and self.selected:
            try:
                self.selected = set_collection(self.selected.id, name or None, db=self.database)
                self.select_note(self.selected)
                self.run_worker(self.refresh_notes(), exclusive=True)
                self.run_worker(self.refresh_organization(), group="organization", exclusive=True)
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)

    def action_delete_note(self) -> None:
        if self.selected:
            self.push_screen(ConfirmDelete(self.selected.title), self._delete_confirmed)

    def _delete_confirmed(self, confirmed: bool | None) -> None:
        if confirmed and self.selected:
            try:
                delete_note(self.selected.id, db=self.database)
                self.selected = None
                self.query_one("#editor").display = False
                self.query_one("#note-list").display = True
                self.run_worker(self._refresh_after_delete(), exclusive=True)
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)

    async def _refresh_after_delete(self) -> None:
        await self.refresh_notes()
        await self.refresh_organization()

    def action_toggle_pin(self) -> None:
        if self.selected:
            try:
                self.selected = set_pinned(self.selected.id, not bool(self.selected.pinned_at), db=self.database)
                self.select_note(self.selected)
                self.run_worker(self.refresh_notes(), exclusive=True)
                self.notify("Note pinned" if self.selected.pinned_at else "Note unpinned")
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)

