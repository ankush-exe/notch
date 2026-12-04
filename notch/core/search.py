"""FTS5-backed literal phrase search."""

from __future__ import annotations

import re

from notch.db.database import Database, get_database
from notch.core.notes import _note
from notch.models import Note


def search_notes(query: str, *, db: Database | None = None, limit: int = 50) -> list[Note]:
    query = query.strip()
    if not query:
        raise ValueError("Search query cannot be empty.")
    if limit < 1:
        raise ValueError("Limit must be a positive integer.")
    db = db or get_database()
    # Treat user input as words joined by AND, never as FTS query syntax.
    terms = re.findall(r"[^\W_]+", query, flags=re.UNICODE)
    if not terms:
        return []
    expression = " AND ".join('"' + term.replace('"', '""') + '"' for term in terms)
    with db.connect() as conn:
        rows = conn.execute("SELECT n.*, c.name AS collection_name FROM notes_fts f JOIN notes n ON n.id=f.note_id LEFT JOIN collections c ON c.id=n.collection_id WHERE notes_fts MATCH ? ORDER BY bm25(notes_fts), n.updated_at DESC LIMIT ?", (expression, limit)).fetchall()
    return [_note(db, row) for row in rows]
