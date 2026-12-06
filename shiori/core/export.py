"""Safe Markdown and plain-text export."""

from __future__ import annotations

import re
from pathlib import Path

from shiori.core.notes import get_note, list_notes
from shiori.db.database import Database
from shiori.models import Note


def render_note(note: Note, format: str = "markdown") -> str:
    if format == "markdown":
        tags = f"\n\nTags: {', '.join(note.tags)}" if note.tags else ""
        collection = f"\nCollection: {note.collection}" if note.collection else ""
        return f"# {note.title}\n\n{note.content}{tags}{collection}\n"
    if format == "text":
        extras = []
        if note.tags:
            extras.append("Tags: " + ", ".join(note.tags))
        if note.collection:
            extras.append("Collection: " + note.collection)
        suffix = "\n" + "\n".join(extras) if extras else ""
        return f"{note.title}\n{'=' * len(note.title)}\n\n{note.content}{suffix}\n"
    raise ValueError("Format must be markdown or text.")


def _filename(note: Note, extension: str) -> str:
    slug = re.sub(r"[^\w.-]+", "-", note.title, flags=re.UNICODE).strip("-.") or "note"
    return f"{slug[:60]}-{note.id}.{extension}"


def export_note(note_id: str, path: str | Path, *, format: str = "markdown", db: Database | None = None) -> Path:
    if format not in {"markdown", "text"}:
        raise ValueError("Format must be markdown or text.")
    note = get_note(note_id, db=db)
    target = Path(path)
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(render_note(note, format))
    return target


def export_all(directory: str | Path, *, format: str = "markdown", db: Database | None = None) -> list[Path]:
    if format not in {"markdown", "text"}:
        raise ValueError("Format must be markdown or text.")
    extension = "md" if format == "markdown" else "txt"
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    notes = list_notes(db=db)
    paths = [target_dir / _filename(note, extension) for note in notes]
    collisions = [path for path in paths if path.exists()]
    if collisions:
        raise FileExistsError(f"Refusing to overwrite existing file: {collisions[0]}")
    for note, path in zip(notes, paths):
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(render_note(note, format))
        outputs.append(path)
    return outputs
