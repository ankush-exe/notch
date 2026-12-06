"""Minimal keyboard-only two-panel terminal interface for SHIORI."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import DescendantFocus
from textual.widgets import Input, Static, TextArea

from shiori.tui.intro import CalligraphyIntro, STROKES
from shiori.tui.preferences import animation_enabled, terminal_supports_animation
from shiori.core.notes import create_note, edit_note, get_note
from shiori.core.search import search_notes
from shiori.core.tree import (
    create_folder,
    delete_node,
    descendants,
    get_node,
    list_nodes,
    rename_node,
)
from shiori.db.database import Database, get_database
from shiori.models import Note, TreeNode


class ExplorerView(VerticalScroll):
    """Focusable viewport; row navigation is handled by Vim-style app bindings."""

    can_focus = True


class ShioriApp(App[None]):
    TITLE = "SHIORI 栞"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen {
        layers: base intro;
        background: #111318;
        color: #e4e6eb;
        overflow: hidden;
    }

    #calligraphy-intro {
        layer: intro;
        position: absolute;
        width: 100%;
        height: 100%;
        content-align: center middle;
        text-align: center;
        color: #eee8df;
        background: #111318;
    }

    #panes {
        height: 1fr;
    }

    #key-hints {
        height: 1;
        padding: 0 1;
        color: #858b98;
        background: #191c22;
    }

    #explorer-pane {
        width: 28;
        min-width: 18;
        max-width: 36;
        height: 1fr;
        padding: 1 1 0 1;
        border-right: solid #30343d;
    }

    #editor-pane {
        width: 1fr;
        height: 1fr;
        padding: 1 2;
    }

    #explorer-heading,
    #editor-heading {
        height: 1;
        color: #858b98;
        text-style: bold;
        padding-left: 1;
    }

    #explorer-pane.focused #explorer-heading,
    #editor-pane.focused #editor-heading {
        color: #d5a0b5;
    }

    #search {
        display: none;
        height: 3;
        margin: 0 0 1 0;
        border: none;
        background: #1a1d24;
    }

    #explorer {
        height: 1fr;
        scrollbar-size-horizontal: 0;
    }

    .tree-row {
        height: 1;
        padding: 0 1;
        color: #c5c8d0;
    }

    .tree-row.cursor {
        background: #282c35;
        color: #f0e8ed;
    }

    .tree-row.open-note {
        color: #e3b4c5;
    }

    .empty-state {
        color: #777e8b;
        padding: 0 1;
    }

    #inline-input {
        height: 1;
        min-height: 1;
        border: none;
        background: #20232b;
        color: #f0e8ed;
    }

    #note-title {
        height: 3;
        margin: 0 0 1 0;
        padding: 0 1;
        border: none;
        background: transparent;
        color: #f0e8ed;
        text-style: bold;
    }

    #note-content {
        height: 1fr;
        border: none;
        background: transparent;
        padding: 0 1;
        color: #d9dce3;
    }

    #note-title:disabled,
    #note-content.-readonly {
        color: #777e8b;
    }
    """

    BINDINGS = [
        Binding("space", "skip_intro", show=False, priority=True),
        Binding("tab", "switch_panel", show=False, priority=True),
        Binding("shift+tab", "focus_title", show=False, priority=True),
        Binding("ctrl+s", "save", show=False, priority=True),
        Binding("escape", "cancel", show=False, priority=True),
        Binding("enter", "open_or_confirm", show=False),
        Binding("j", "move_down", show=False),
        Binding("down", "move_down", show=False),
        Binding("k", "move_up", show=False),
        Binding("up", "move_up", show=False),
        Binding("h", "collapse_or_parent", show=False),
        Binding("l", "expand_or_child", show=False),
        Binding("g", "vim_g", show=False),
        Binding("G", "move_last", show=False),
        Binding("n", "new_note", show=False),
        Binding("f", "new_folder", show=False),
        Binding("r", "rename_node", show=False),
        Binding("d", "delete_node", show=False),
        Binding("y", "confirm_delete", show=False),
        Binding("slash", "focus_search", show=False),
        Binding("q", "quit", show=False),
    ]

    def __init__(
        self,
        database_path: str | Path | None = None,
        initial_note_id: str | None = None,
        start_editing: bool = False,
        no_animation: bool = False,
    ) -> None:
        super().__init__()
        self.database: Database = get_database(database_path)
        self.initial_note_id = initial_note_id
        self.start_editing = start_editing
        self.no_animation = no_animation
        self._intro_requested = not no_animation and animation_enabled()
        self._intro_progress = 0.0
        self._intro_elapsed = 0.0
        self._intro_timer = None
        self.workspace_id = "default"
        self.cursor_id: str | None = None
        self.open_note_id: str | None = None
        self.current_note: Note | None = None
        self.dirty = False
        self._loading_editor = False
        self._panel = "explorer"
        self.expanded_ids: set[str] = set()
        self.visible_rows: list[tuple[TreeNode, int, bool, str]] = []
        self.row_widgets: dict[str, Static] = {}
        self.inline_mode: str | None = None
        self.inline_node_id: str | None = None
        self.inline_parent_id: str | None = None
        self.pending_delete_id: str | None = None
        self.search_active = False
        self.search_query = ""
        self._last_g_at = 0.0

    def run(
        self,
        *,
        headless: bool = False,
        inline: bool = False,
        inline_no_clear: bool = False,
        mouse: bool = False,
        size: tuple[int, int] | None = None,
        auto_pilot=None,
    ):
        """Always run with terminal mouse reporting disabled."""
        self._show_intro = self._can_show_intro(headless=headless, size=size)
        return super().run(
            headless=headless,
            inline=inline,
            inline_no_clear=inline_no_clear,
            mouse=False,
            size=size,
            auto_pilot=auto_pilot,
        )

    def _can_show_intro(self, *, headless: bool, size: tuple[int, int] | None) -> bool:
        return bool(
            self._intro_requested
            and not headless
            and terminal_supports_animation()
            and size is None
        )

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Keep explorer commands out of editor and input text."""
        if action == "skip_intro":
            return bool(getattr(self, "_show_intro", False))
        if action in {"switch_panel", "cancel"}:
            return True

        focused = self.focused
        if isinstance(focused, (Input, TextArea)):
            if action == "save" and focused.id in {"note-title", "note-content"}:
                return True
            if action == "focus_title" and focused.id == "note-content":
                return True
            if action == "confirm_delete":
                return self.pending_delete_id is not None and self._panel == "explorer"
            return False

        if action == "save":
            return self._panel == "editor"
        if action == "focus_title":
            return False
        if action == "confirm_delete":
            return self.pending_delete_id is not None and self._panel == "explorer"
        if self._panel != "explorer":
            return False
        try:
            return focused is self.query_one("#explorer", ExplorerView)
        except Exception:
            return False

    def compose(self) -> ComposeResult:
        with Horizontal(id="panes"):
            with Vertical(id="explorer-pane", classes="focused"):
                yield Static("EXPLORER", id="explorer-heading")
                yield Input(placeholder="Search notes…", id="search")
                yield ExplorerView(id="explorer")
            with Vertical(id="editor-pane"):
                yield Static("WRITE-UP", id="editor-heading")
                yield Input(placeholder="Select a note", id="note-title", disabled=True)
                yield TextArea(id="note-content", soft_wrap=True, read_only=True)
        yield Static("", id="key-hints")
        if getattr(self, "_show_intro", False):
            yield CalligraphyIntro("", id="calligraphy-intro")

    async def on_mount(self) -> None:
        self._set_panel("explorer")
        if self.initial_note_id:
            try:
                initial_node = get_node(self.initial_note_id, db=self.database)
                self.workspace_id = initial_node.workspace_id
                ancestor_id = initial_node.parent_id
                while ancestor_id:
                    self.expanded_ids.add(ancestor_id)
                    ancestor_id = get_node(ancestor_id, db=self.database).parent_id
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)
        await self.refresh_explorer()
        if self.initial_note_id:
            try:
                self._load_note(get_note(self.initial_note_id, db=self.database))
                self.cursor_id = self.initial_note_id
                await self.refresh_explorer(focus_id=self.initial_note_id)
                self._focus_editor(title=self.start_editing)
            except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
                self._show_error(exc)
                self._focus_explorer()
        else:
            self._focus_explorer()
        if getattr(self, "_show_intro", False):
            try:
                self._intro_timer = self.set_interval(0.06, self._advance_intro)
                self.query_one("#calligraphy-intro", CalligraphyIntro).render_frame(0, "write")
            except Exception:
                self.action_skip_intro()

    def _advance_intro(self) -> None:
        if not self.is_mounted or not getattr(self, "_show_intro", False):
            return
        try:
            self._intro_elapsed += 0.06
            if self._intro_progress < len(STROKES):
                self._intro_progress = min(float(len(STROKES)), self._intro_progress + 0.34)
                phase = "write"
            elif self._intro_elapsed < len(STROKES) / 0.34 * 0.06 + 0.32:
                phase = "hold"
            elif self._intro_elapsed < len(STROKES) / 0.34 * 0.06 + 0.52:
                phase = "name"
            elif self._intro_elapsed < len(STROKES) / 0.34 * 0.06 + 0.72:
                phase = "tagline"
            elif self._intro_elapsed < len(STROKES) / 0.34 * 0.06 + 0.92:
                phase = "credit"
            else:
                self.action_skip_intro()
                return
            self.query_one("#calligraphy-intro", CalligraphyIntro).render_frame(
                self._intro_progress if phase == "write" else float(len(STROKES)), phase
            )
        except Exception:
            # A broken glyph renderer must never leave the workspace obscured.
            self.action_skip_intro()

    def action_skip_intro(self) -> None:
        if not getattr(self, "_show_intro", False):
            return
        self._show_intro = False
        if self._intro_timer is not None:
            self._intro_timer.stop()
            self._intro_timer = None
        try:
            self.query_one("#calligraphy-intro").remove()
        except Exception:
            pass
        self._focus_explorer()

    def on_resize(self, event) -> None:
        if self.is_mounted:
            if getattr(self, "_show_intro", False) and (event.size.width < 44 or event.size.height < 22):
                self.action_skip_intro()
            width = max(18, min(36, int(event.size.width * 0.27)))
            self.query_one("#explorer-pane").styles.width = width
            self._update_key_hints()

    def on_descendant_focus(self, event: DescendantFocus) -> None:
        if not self.is_mounted:
            return
        widget_id = getattr(event.widget, "id", None)
        if widget_id in {"explorer", "inline-input", "search"}:
            self._set_panel("explorer")
        elif widget_id in {"note-title", "note-content"}:
            self._set_panel("editor")

    def _set_panel(self, panel: str) -> None:
        self._panel = panel
        if not self.is_mounted:
            return
        self.query_one("#explorer-pane").set_class(panel == "explorer", "focused")
        self.query_one("#editor-pane").set_class(panel == "editor", "focused")
        self._update_key_hints()

    def _update_key_hints(self) -> None:
        if not self.is_mounted:
            return
        if self.pending_delete_id:
            hint = "Enter/y confirm delete  ·  Esc cancel"
        elif self.inline_mode:
            hint = "Enter confirm  ·  Esc cancel"
        elif self.query_one("#search", Input).display:
            hint = "Enter search  ·  Esc clear"
        elif self._panel == "editor":
            hint = "Tab explorer  ·  Shift+Tab title  ·  Ctrl+S save  ·  Esc return"
        elif self.search_active:
            hint = "j/k move  ·  Enter open  ·  Esc clear search  ·  Tab editor"
        elif self.size.width < 90:
            hint = "j/k move  ·  Enter open  ·  n new  ·  r rename  ·  d delete  ·  / search  ·  Tab focus"
        elif self.size.width < 120:
            hint = "j/k move  ·  h/l fold  ·  Enter open  ·  n new  ·  f folder  ·  r rename  ·  d delete  ·  / search  ·  Tab focus"
        else:
            hint = "j/k move  ·  h/l fold  ·  gg/G jump  ·  Enter open  ·  n note  ·  f folder  ·  r rename  ·  d delete  ·  / search  ·  Tab editor  ·  q quit"
        self.query_one("#key-hints", Static).update(hint)

    def _focus_explorer(self) -> None:
        self._set_panel("explorer")
        if self.inline_mode:
            self.query_one("#inline-input", Input).focus()
        elif self.query_one("#search", Input).display:
            self.query_one("#search", Input).focus()
        else:
            self.query_one("#explorer", ExplorerView).focus()

    def _focus_editor(self, *, title: bool = False) -> None:
        self._set_panel("editor")
        widget = self.query_one("#note-title", Input) if title else self.query_one("#note-content", TextArea)
        widget.focus()

    def _show_error(self, error: Exception) -> None:
        self.notify(str(error), severity="error")

    def _load_note(self, note: Note) -> None:
        self.workspace_id = get_node(note.id, db=self.database).workspace_id
        self._loading_editor = True
        self.current_note = note
        self.open_note_id = note.id
        title = self.query_one("#note-title", Input)
        content = self.query_one("#note-content", TextArea)
        title.disabled = False
        content.read_only = False
        title.value = note.title
        content.text = note.content
        self.dirty = False
        self._loading_editor = False

    def select_note(self, note: Note) -> None:
        """Load a note into the editor; retained for callers that open a note directly."""
        self._load_note(note)

    def show_editor(self, editing: bool = False) -> None:
        """Compatibility helper: the V2 editor is always editable."""
        if self.open_note_id:
            self._focus_editor(title=editing)

    async def refresh_explorer(self, *, focus_id: str | None = None) -> None:
        container = self.query_one("#explorer", ExplorerView)
        previous_cursor = focus_id or self.cursor_id
        nodes: list[TreeNode]
        labels: dict[str, str] = {}
        if self.search_active:
            matches = search_notes(self.search_query, db=self.database, limit=1000)
            nodes = [get_node(note.id, db=self.database) for note in matches]
            labels = {note.id: note.path or note.title for note in matches}
            rows = [(node, 0, False, labels.get(node.id, node.title)) for node in nodes]
        else:
            nodes = list_nodes(db=self.database, workspace_id=self.workspace_id)
            by_parent: dict[str | None, list[TreeNode]] = {}
            for node in nodes:
                by_parent.setdefault(node.parent_id, []).append(node)

            rows = []

            def append_children(parent_id: str | None, depth: int) -> None:
                for node in by_parent.get(parent_id, []):
                    children = by_parent.get(node.id, [])
                    rows.append((node, depth, bool(children), node.title))
                    if children and node.id in self.expanded_ids:
                        append_children(node.id, depth + 1)

            append_children(None, 0)

        self.visible_rows = rows
        visible_ids = {row[0].id for row in rows}
        if previous_cursor in visible_ids:
            self.cursor_id = previous_cursor
        elif rows and self.search_active:
            self.cursor_id = rows[0][0].id
        else:
            self.cursor_id = None

        widgets = []
        self.row_widgets.clear()
        inline_insert_at: int | None = None
        inline_depth = 0
        if self.inline_mode == "rename" and self.inline_node_id:
            inline_insert_at = next((i for i, row in enumerate(rows) if row[0].id == self.inline_node_id), None)
            if inline_insert_at is not None:
                inline_depth = rows[inline_insert_at][1]
        elif self.inline_mode in {"create_note", "create_folder"}:
            inline_insert_at, inline_depth = self._inline_position(rows)

        for index, (node, depth, has_children, label) in enumerate(rows):
            if inline_insert_at == index:
                widgets.append(self._make_inline_input(inline_depth))
                if self.inline_mode == "rename":
                    continue
            marker = ""
            if node.kind == "folder":
                marker = ("▾ " if node.id in self.expanded_ids else "▸ ") if has_children else "  "
                label = f"{marker}{label}/"
            elif has_children:
                marker = "▾ " if node.id in self.expanded_ids else "▸ "
                label = f"{marker}{label}"
            else:
                label = f"  {label}"
            classes = ["tree-row"]
            if node.id == self.cursor_id:
                classes.append("cursor")
            if node.id == self.open_note_id:
                classes.append("open-note")
            row_widget = Static(label, classes=" ".join(classes), markup=False)
            row_widget.styles.padding = (0, 1, 0, depth * 2)
            widgets.append(row_widget)
            self.row_widgets[node.id] = row_widget
        if inline_insert_at == len(rows):
            widgets.append(self._make_inline_input(inline_depth))
        if not widgets:
            message = "No matches." if self.search_active else "No notes yet. Press n to create one."
            widgets.append(Static(message, classes="empty-state", markup=False))

        await container.remove_children()
        await container.mount(*widgets)
        if self.inline_mode:
            self.query_one("#inline-input", Input).focus()
        elif self.cursor_id and self.cursor_id in self.row_widgets:
            self.row_widgets[self.cursor_id].scroll_visible(animate=False)
        self._set_panel(self._panel)

    def _inline_position(self, rows: list[tuple[TreeNode, int, bool, str]]) -> tuple[int, int]:
        parent_id = self.inline_parent_id
        if parent_id is None:
            return len(rows), 0
        parent_index = next((i for i, row in enumerate(rows) if row[0].id == parent_id), None)
        if parent_index is None:
            return len(rows), 0
        parent_depth = rows[parent_index][1]
        index = parent_index + 1
        while index < len(rows) and rows[index][1] > parent_depth:
            index += 1
        return index, parent_depth + 1

    def _make_inline_input(self, depth: int) -> Input:
        if self.inline_mode == "rename" and self.inline_node_id:
            value = get_node(self.inline_node_id, db=self.database).title
            placeholder = "Rename"
        else:
            value = ""
            placeholder = "New folder" if self.inline_mode == "create_folder" else "New note"
        field = Input(value=value, placeholder=placeholder, id="inline-input")
        field.styles.margin = (0, 0, 0, depth * 2)
        return field

    def _sync_cursor_style(self) -> None:
        for node_id, widget in self.row_widgets.items():
            widget.set_class(node_id == self.cursor_id, "cursor")
            widget.set_class(node_id == self.open_note_id, "open-note")
        if self.cursor_id and self.cursor_id in self.row_widgets:
            self.row_widgets[self.cursor_id].scroll_visible(animate=False)

    def _active_node(self) -> TreeNode | None:
        if not self.cursor_id:
            return None
        try:
            return get_node(self.cursor_id, db=self.database)
        except ValueError:
            return None

    def _move_cursor(self, offset: int) -> None:
        if not self.visible_rows:
            return
        ids = [row[0].id for row in self.visible_rows]
        if self.cursor_id is None:
            index = 0 if offset > 0 else len(ids) - 1
        else:
            try:
                index = ids.index(self.cursor_id) + offset
            except ValueError:
                index = 0 if offset > 0 else len(ids) - 1
        index = max(0, min(len(ids) - 1, index))
        self.cursor_id = ids[index]
        self._sync_cursor_style()

    def action_move_down(self) -> None:
        self._move_cursor(1)

    def action_move_up(self) -> None:
        self._move_cursor(-1)

    def action_move_last(self) -> None:
        if self.visible_rows:
            self.cursor_id = self.visible_rows[-1][0].id
            self._sync_cursor_style()

    def action_vim_g(self) -> None:
        now = time.monotonic()
        if self._last_g_at and now - self._last_g_at < 0.8:
            self._last_g_at = 0.0
            if self.visible_rows:
                self.cursor_id = self.visible_rows[0][0].id
                self._sync_cursor_style()
        else:
            self._last_g_at = now

    def action_collapse_or_parent(self) -> None:
        node = self._active_node()
        if node is None:
            return
        if node.id in self.expanded_ids:
            self.expanded_ids.remove(node.id)
            self.run_worker(self.refresh_explorer(focus_id=node.id), exclusive=True)
            return
        if node.parent_id and any(row[0].id == node.parent_id for row in self.visible_rows):
            self.cursor_id = node.parent_id
            self._sync_cursor_style()
        elif node.parent_id is None:
            self.cursor_id = None
            self._sync_cursor_style()

    def action_expand_or_child(self) -> None:
        node = self._active_node()
        if node is None:
            if self.visible_rows:
                self.cursor_id = self.visible_rows[0][0].id
                self._sync_cursor_style()
            return
        children = [item for item in list_nodes(db=self.database, workspace_id=node.workspace_id) if item.parent_id == node.id]
        if not children:
            return
        if node.id not in self.expanded_ids:
            self.expanded_ids.add(node.id)
            self.run_worker(self.refresh_explorer(focus_id=node.id), exclusive=True)
            return
        ids = [row[0].id for row in self.visible_rows]
        try:
            index = ids.index(node.id)
        except ValueError:
            return
        if index + 1 < len(ids) and self.visible_rows[index + 1][0].parent_id == node.id:
            self.cursor_id = ids[index + 1]
            self._sync_cursor_style()

    def action_switch_panel(self) -> None:
        if self._panel == "explorer":
            self._focus_editor()
        else:
            self._focus_explorer()

    def action_focus_title(self) -> None:
        if self._panel == "editor" and self.open_note_id:
            self._focus_editor(title=True)

    def action_focus_search(self) -> None:
        if self.inline_mode or self.pending_delete_id:
            return
        search = self.query_one("#search", Input)
        search.display = True
        search.value = self.search_query
        search.focus()
        self._update_key_hints()

    @on(Input.Submitted, "#search")
    async def search_submitted(self, event: Input.Submitted) -> None:
        self.search_query = event.value.strip()
        self.search_active = bool(self.search_query)
        self.query_one("#search", Input).display = False
        await self.refresh_explorer()
        self._focus_explorer()

    @on(Input.Submitted, "#inline-input")
    async def inline_submitted(self, event: Input.Submitted) -> None:
        value = event.value.strip()
        mode = self.inline_mode
        if not value or mode is None:
            await self.cancel_inline()
            return
        try:
            if self.dirty and not self._save_current():
                return
            if mode == "create_note":
                parent_id = self.inline_parent_id
                if parent_id is not None and get_node(parent_id, db=self.database).kind != "folder":
                    raise ValueError("New notes from the Explorer can be placed inside folders or at workspace root.")
                note = create_note(
                    value,
                    parent_id=parent_id,
                    workspace_id=self.workspace_id,
                    db=self.database,
                )
                self.inline_mode = None
                self.inline_parent_id = None
                self.search_active = False
                self.search_query = ""
                self._load_note(note)
                self.cursor_id = note.id
                await self.refresh_explorer(focus_id=note.id)
                self._focus_editor()
            elif mode == "create_folder":
                folder = create_folder(
                    value,
                    parent_id=self.inline_parent_id,
                    workspace_id=self.workspace_id,
                    db=self.database,
                )
                self.inline_mode = None
                self.inline_parent_id = None
                self.cursor_id = folder.id
                await self.refresh_explorer(focus_id=folder.id)
                self._focus_explorer()
            elif mode == "rename" and self.inline_node_id:
                node_id = self.inline_node_id
                rename_node(node_id, value, db=self.database)
                self.inline_mode = None
                self.inline_node_id = None
                if self.open_note_id == node_id:
                    self._load_note(get_note(node_id, db=self.database))
                await self.refresh_explorer(focus_id=node_id)
                self._focus_explorer()
        except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
            self._show_error(exc)

    @on(Input.Submitted, "#note-title")
    def title_submitted(self) -> None:
        self.run_worker(self.save_editor(), exclusive=True)

    @on(Input.Changed, "#note-title")
    def title_changed(self) -> None:
        if not self._loading_editor and self.open_note_id:
            self.dirty = True

    @on(TextArea.Changed)
    def content_changed(self) -> None:
        if not self._loading_editor and self.open_note_id:
            self.dirty = True

    async def action_open_or_confirm(self) -> None:
        if self.pending_delete_id:
            await self.confirm_pending_delete()
            return
        node = self._active_node()
        if node is None:
            return
        children = [item for item in list_nodes(db=self.database, workspace_id=node.workspace_id) if item.parent_id == node.id]
        if node.kind == "folder":
            if node.id in self.expanded_ids:
                self.expanded_ids.remove(node.id)
            elif children:
                self.expanded_ids.add(node.id)
            await self.refresh_explorer(focus_id=node.id)
            self._focus_explorer()
        elif node.kind == "note":
            await self.open_note(node.id)

    async def open_note(self, note_id: str) -> None:
        if self.dirty and not self._save_current():
            return
        try:
            self._load_note(get_note(note_id, db=self.database))
            self.cursor_id = note_id
            await self.refresh_explorer(focus_id=note_id)
            self._focus_editor()
        except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
            self._show_error(exc)

    def _save_current(self) -> bool:
        if not self.open_note_id:
            return True
        try:
            self.current_note = edit_note(
                self.open_note_id,
                title=self.query_one("#note-title", Input).value,
                content=self.query_one("#note-content", TextArea).text,
                db=self.database,
            )
            self.dirty = False
            return True
        except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
            self._show_error(exc)
            return False

    async def save_editor(self) -> None:
        if not self.open_note_id:
            return
        if self._save_current():
            await self.refresh_explorer(focus_id=self.cursor_id)
            self.notify("Saved")

    def action_save(self) -> None:
        self.run_worker(self.save_editor(), exclusive=True)

    def action_cancel(self) -> None:
        if self.pending_delete_id:
            self.pending_delete_id = None
            self._update_explorer_heading()
            self._focus_explorer()
            return
        if self.inline_mode:
            self.run_worker(self.cancel_inline(), exclusive=True)
            return
        search = self.query_one("#search", Input)
        if search.display or self.search_active:
            search.display = False
            search.value = ""
            self.search_active = False
            self.search_query = ""
            self.run_worker(self.refresh_explorer(), exclusive=True)
            self._focus_explorer()
            return
        if self._panel == "editor":
            self._focus_explorer()

    async def cancel_inline(self) -> None:
        self.inline_mode = None
        self.inline_node_id = None
        self.inline_parent_id = None
        await self.refresh_explorer(focus_id=self.cursor_id)
        self._focus_explorer()

    def action_new_note(self) -> None:
        if self.pending_delete_id:
            self.pending_delete_id = None
            self._update_explorer_heading()
            return
        if self.inline_mode:
            return
        self.run_worker(self.begin_inline_create("create_note"), exclusive=True)

    def action_new_folder(self) -> None:
        if self.inline_mode or self.pending_delete_id:
            return
        self.run_worker(self.begin_inline_create("create_folder"), exclusive=True)

    async def begin_inline_create(self, mode: str) -> None:
        if self.dirty and not self._save_current():
            return
        node = self._active_node()
        parent_id = self._creation_parent_id(node)
        if node:
            self.workspace_id = node.workspace_id
        self.search_active = False
        self.search_query = ""
        self.query_one("#search", Input).display = False
        self.inline_mode = mode
        self.inline_node_id = None
        self.inline_parent_id = parent_id
        if parent_id:
            self.expanded_ids.add(parent_id)
        await self.refresh_explorer()

    def _creation_parent_id(self, node: TreeNode | None) -> str | None:
        """Place TUI-created notes in a folder or at workspace root, never under a note."""
        if node is None:
            return None
        if node.kind == "folder":
            return node.id
        ancestor_id = node.parent_id
        while ancestor_id:
            ancestor = get_node(ancestor_id, db=self.database)
            if ancestor.kind == "folder":
                return ancestor.id
            ancestor_id = ancestor.parent_id
        return None

    def action_rename_node(self) -> None:
        node = self._active_node()
        if node is None or self.inline_mode or self.pending_delete_id:
            return
        self.run_worker(self.begin_inline_rename(node.id), exclusive=True)

    async def begin_inline_rename(self, node_id: str) -> None:
        if self.dirty and not self._save_current():
            return
        self.inline_mode = "rename"
        self.inline_node_id = node_id
        self.inline_parent_id = None
        await self.refresh_explorer(focus_id=node_id)

    def action_delete_node(self) -> None:
        node = self._active_node()
        if node is None or self.inline_mode or self.pending_delete_id:
            return
        self.pending_delete_id = node.id
        self._update_explorer_heading()

    def _update_explorer_heading(self) -> None:
        heading = self.query_one("#explorer-heading", Static)
        if not self.pending_delete_id:
            heading.update("EXPLORER")
            self._update_key_hints()
            return
        try:
            node = get_node(self.pending_delete_id, db=self.database)
            count = max(0, len(descendants(node.id, db=self.database)) - 1)
            nested = f" + {count} nested" if count else ""
            heading.update(f"Delete {node.title}{nested}? Enter/y confirms · Esc cancels")
        except (ValueError, OSError, RuntimeError, sqlite3.Error):
            heading.update("Delete this item? Enter/y confirms · Esc cancels")
        self._update_key_hints()

    def action_confirm_delete(self) -> None:
        if self.pending_delete_id:
            self.run_worker(self.confirm_pending_delete(), exclusive=True)

    async def confirm_pending_delete(self) -> None:
        node_id = self.pending_delete_id
        if not node_id:
            return
        self.pending_delete_id = None
        self._update_explorer_heading()
        try:
            removed_ids = {node.id for node in descendants(node_id, db=self.database)}
            delete_node(node_id, db=self.database)
            if self.open_note_id in removed_ids:
                self.open_note_id = None
                self.current_note = None
                self._loading_editor = True
                self.query_one("#note-title", Input).value = ""
                self.query_one("#note-title", Input).disabled = True
                self.query_one("#note-content", TextArea).text = ""
                self.query_one("#note-content", TextArea).read_only = True
                self._loading_editor = False
                self.dirty = False
            self.cursor_id = None
            await self.refresh_explorer()
            self._focus_explorer()
        except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
            self._show_error(exc)

    async def action_quit(self) -> None:
        if self.dirty and not self._save_current():
            return
        self.exit()


__all__ = ["ShioriApp"]
