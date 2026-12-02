"""Note creation, retrieval, editing, deletion, and pinning."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from notch.db.database import Database, get_database, utc_now
from notch.core.names import clean_name, name_key
from notch.models import Note


def _note(db: Database, row) -> Note:
    with db.connect() as conn:
        tags = tuple(r[0] for r in conn.execute("SELECT t.name FROM tags t JOIN note_tags nt ON nt.tag_id=t.id WHERE nt.note_id=? ORDER BY t.name COLLATE NOCASE", (row["id"],)))
        collection = row["collection_name"] if "collection_name" in row.keys() else None
    return Note(row["id"], row["title"], row["content"], row["created_at"], row["updated_at"], row["pinned_at"], collection, tags)


def _fetch(db: Database, note_id: str):
    with db.connect() as conn:
        row = conn.execute("SELECT n.*, c.name AS collection_name FROM notes n LEFT JOIN collections c ON c.id=n.collection_id WHERE n.id=?", (note_id,)).fetchone()
        if row is None:
            row = conn.execute("SELECT n.*, c.name AS collection_name FROM notes n LEFT JOIN collections c ON c.id=n.collection_id WHERE n.id LIKE ? ORDER BY n.id LIMIT 2", (note_id + "%",)).fetchone()
            if row is not None:
                matches = conn.execute("SELECT COUNT(*) FROM notes WHERE id LIKE ?", (note_id + "%",)).fetchone()[0]
                if matches > 1:
                    raise ValueError(f"Note ID prefix '{note_id}' is ambiguous; use the full ID.")
        return row


def create_note(title: str, content: str = "", *, db: Database | None = None, tags: Iterable[str] = (), collection: str | None = None) -> Note:
    db = db or get_database()
    title = title.strip()
    if not title:
        raise ValueError("A note title cannot be empty.")
    normalized_tags: dict[str, str] = {}
    for tag in tags:
        cleaned = clean_name(tag, "Tag")
        normalized_tags.setdefault(name_key(cleaned), cleaned)
    collection_name = clean_name(collection, "Collection") if collection is not None else None
    now = utc_now()
    with db.transaction() as conn:
        note_id = uuid.uuid4().hex[:12]
        while conn.execute("SELECT 1 FROM notes WHERE id=?", (note_id,)).fetchone():
            note_id = uuid.uuid4().hex[:12]
        collection_id = None
        if collection_name is not None:
            key = name_key(collection_name)
            row = conn.execute("SELECT id FROM collections WHERE name_key=?", (key,)).fetchone()
            collection_id = row[0] if row else uuid.uuid4().hex
            if row is None:
                conn.execute("INSERT INTO collections(id,name,name_key,created_at,updated_at) VALUES(?,?,?,?,?)", (collection_id, collection_name, key, now, now))
            else:
                conn.execute("UPDATE collections SET updated_at=? WHERE id=?", (now, collection_id))
        conn.execute("INSERT INTO notes(id,title,content,created_at,updated_at,collection_id) VALUES(?,?,?,?,?,?)", (note_id, title, content, now, now, collection_id))
        for key, name in normalized_tags.items():
            row = conn.execute("SELECT id FROM tags WHERE name_key=?", (key,)).fetchone()
            tag_id = row[0] if row else uuid.uuid4().hex
            if row is None:
                conn.execute("INSERT INTO tags(id,name,name_key,created_at) VALUES(?,?,?,?)", (tag_id, name, key, now))
            conn.execute("INSERT INTO note_tags(note_id,tag_id) VALUES(?,?)", (note_id, tag_id))
    return get_note(note_id, db=db)


def get_note(note_id: str, *, db: Database | None = None) -> Note:
    db = db or get_database()
    row = _fetch(db, note_id)
    if row is None:
        raise ValueError(f"No note found with ID '{note_id}'.")
    return _note(db, row)


def list_notes(*, db: Database | None = None, section: str = "all", tag: str | None = None, collection: str | None = None, limit: int | None = None) -> list[Note]:
    db = db or get_database()
    sql = "SELECT DISTINCT n.*, c.name AS collection_name FROM notes n LEFT JOIN collections c ON c.id=n.collection_id"
    args: list[object] = []
    where: list[str] = []
    if section == "pinned":
        where.append("n.pinned_at IS NOT NULL")
    elif section == "recent":
        pass
    elif section != "all":
        raise ValueError("Section must be all, recent, or pinned.")
    if tag:
        sql += " JOIN note_tags nt ON nt.note_id=n.id JOIN tags t ON t.id=nt.tag_id"
        where.append("t.name_key = ?")
        args.append(name_key(tag.strip()))
    if collection:
        where.append("c.name_key = ?")
        args.append(name_key(collection.strip()))
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY n.updated_at DESC" if section == "recent" else " ORDER BY (n.pinned_at IS NOT NULL) DESC, n.updated_at DESC"
    if section == "recent" and limit is None:
        limit = 20
    if limit is not None:
        if limit < 1:
            raise ValueError("Limit must be a positive integer.")
        sql += " LIMIT ?"
        args.append(limit)
    with db.connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_note(db, row) for row in rows]


def edit_note(note_id: str, *, title: str | None = None, content: str | None = None, db: Database | None = None) -> Note:
    db = db or get_database()
    current = get_note(note_id, db=db)
    new_title = title.strip() if title is not None else current.title
    if not new_title:
        raise ValueError("A note title cannot be empty.")
    new_content = content if content is not None else current.content
    with db.transaction() as conn:
        conn.execute("UPDATE notes SET title=?, content=?, updated_at=? WHERE id=?", (new_title, new_content, utc_now(), current.id))
    return get_note(current.id, db=db)


def delete_note(note_id: str, *, db: Database | None = None) -> None:
    db = db or get_database()
    current = get_note(note_id, db=db)
    with db.transaction() as conn:
        conn.execute("DELETE FROM notes WHERE id=?", (current.id,))
        conn.execute("DELETE FROM tags WHERE NOT EXISTS (SELECT 1 FROM note_tags WHERE tag_id=tags.id)")


def set_pinned(note_id: str, pinned: bool, *, db: Database | None = None) -> Note:
    db = db or get_database()
    current = get_note(note_id, db=db)
    with db.transaction() as conn:
        conn.execute("UPDATE notes SET pinned_at=?, updated_at=? WHERE id=?", (utc_now() if pinned else None, utc_now(), current.id))
    return get_note(current.id, db=db)
