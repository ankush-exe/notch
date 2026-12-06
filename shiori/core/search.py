"""FTS5-backed literal phrase search."""

from __future__ import annotations

import re

from shiori.db.database import Database, get_database
from shiori.core.notes import _note
from shiori.models import Note
from shiori.core.names import name_key


def search_notes(query: str, *, db: Database | None = None, limit: int = 50) -> list[Note]:
    query = query.strip()
    if not query:
        raise ValueError("Search query cannot be empty.")
    if limit < 1:
        raise ValueError("Limit must be a positive integer.")
    db = db or get_database()
    # Filter expressions are literal values; remaining text becomes literal FTS terms.
    filters: dict[str, str] = {}
    def remove_filter(match):
        filters[match.group(1).casefold()] = match.group(2)
        return " "
    text_query = re.sub(r"(?:^|\s)(tag|collection):([^\s]+)", remove_filter, query, flags=re.IGNORECASE).strip()
    terms = re.findall(r"[^\W_]+", text_query, flags=re.UNICODE)
    if not terms and not filters:
        return []
    expression = " AND ".join('"' + term.replace('"', '""') + '"' for term in terms)
    with db.connect() as conn:
        joins = " LEFT JOIN collections c ON c.id=n.collection_id"
        where: list[str] = []
        args: list[object] = []
        rank = "n.updated_at DESC"
        if terms:
            joins = " JOIN notes_fts f ON f.note_id=n.id" + joins
            where.append("notes_fts MATCH ?")
            args.append(expression)
            rank = "bm25(notes_fts), n.updated_at DESC"
        if "tag" in filters:
            where.append("EXISTS (SELECT 1 FROM note_tags nt JOIN tags t ON t.id=nt.tag_id WHERE nt.note_id=n.id AND t.name_key=?)")
            args.append(name_key(filters["tag"]))
        if "collection" in filters:
            where.append("c.name_key=?")
            args.append(name_key(filters["collection"]))
        sql = "SELECT DISTINCT n.*, c.name AS collection_name FROM notes n" + joins
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += f" ORDER BY {rank} LIMIT ?"
        args.append(limit)
        rows = conn.execute(sql, args).fetchall()
    return [_note(db, row) for row in rows]
