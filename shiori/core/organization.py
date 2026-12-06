"""Tag and collection management."""

from __future__ import annotations

import uuid

from shiori.db.database import Database, get_database, utc_now
from shiori.core.notes import get_note
from shiori.core.names import clean_name, name_key
from shiori.models import Note


def add_tag(note_id: str, name: str, *, db: Database | None = None) -> Note:
    db = db or get_database()
    note = get_note(note_id, db=db)
    name = clean_name(name, "Tag")
    with db.transaction() as conn:
        key = name_key(name)
        row = conn.execute("SELECT id FROM tags WHERE name_key=?", (key,)).fetchone()
        tag_id = row[0] if row else uuid.uuid4().hex
        if row is None:
            conn.execute("INSERT INTO tags(id,name,name_key,created_at) VALUES(?,?,?,?)", (tag_id, name, key, utc_now()))
        conn.execute("INSERT OR IGNORE INTO note_tags(note_id,tag_id) VALUES(?,?)", (note.id, tag_id))
        conn.execute("UPDATE notes SET updated_at=? WHERE id=?", (utc_now(), note.id))
    return get_note(note.id, db=db)


def remove_tag(note_id: str, name: str, *, db: Database | None = None) -> Note:
    db = db or get_database()
    note = get_note(note_id, db=db)
    with db.transaction() as conn:
        conn.execute("DELETE FROM note_tags WHERE note_id=? AND tag_id IN (SELECT id FROM tags WHERE name_key=?)", (note.id, name_key(name.strip())))
        conn.execute("DELETE FROM tags WHERE NOT EXISTS (SELECT 1 FROM note_tags WHERE tag_id=tags.id)")
        conn.execute("UPDATE notes SET updated_at=? WHERE id=?", (utc_now(), note.id))
    return get_note(note.id, db=db)


def list_tags(*, db: Database | None = None) -> list[str]:
    db = db or get_database()
    with db.connect() as conn:
        return [row[0] for row in conn.execute("SELECT name FROM tags ORDER BY name COLLATE NOCASE")]


def set_collection(note_id: str, name: str | None, *, db: Database | None = None) -> Note:
    db = db or get_database()
    note = get_note(note_id, db=db)
    collection_id = None
    if name is not None:
        name = clean_name(name, "Collection")
    with db.transaction() as conn:
        if name is not None:
            key = name_key(name)
            row = conn.execute("SELECT id FROM collections WHERE name_key=?", (key,)).fetchone()
            collection_id = row[0] if row else uuid.uuid4().hex
            if row is None:
                now = utc_now()
                conn.execute("INSERT INTO collections(id,name,name_key,created_at,updated_at) VALUES(?,?,?,?,?)", (collection_id, name, key, now, now))
            else:
                conn.execute("UPDATE collections SET updated_at=? WHERE id=?", (utc_now(), collection_id))
        conn.execute("UPDATE notes SET collection_id=?, updated_at=? WHERE id=?", (collection_id, utc_now(), note.id))
    return get_note(note.id, db=db)


def list_collections(*, db: Database | None = None) -> list[str]:
    db = db or get_database()
    with db.connect() as conn:
        return [row[0] for row in conn.execute("SELECT name FROM collections ORDER BY name COLLATE NOCASE")]
