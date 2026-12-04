# NOTCH architecture

## Boundaries

- `notch/cli`: Typer argument parsing and terminal output.
- `notch/tui`: Textual navigation, editor, search, and confirmation screens.
- `notch/core`: shared note, search, organization, and export operations. It has no dependency on either interface.
- `notch/db`: SQLite connections, transactions, data-directory resolution, and versioned SQL migrations.
- `notch/models.py`: immutable records returned to interfaces.

The CLI and TUI pass the same `Database` instance into core operations. Both interfaces support search and organization; the TUI can assign/remove tags and assign or clear collections from its note view. SQLite is the source of truth; FTS5 is maintained by database triggers.

## V1 schema

- `notes`: opaque ID, title, Markdown content, created/updated timestamps, nullable pinned timestamp, nullable collection foreign key.
- `tags`: unique display name and Unicode case-folded unique key.
- `note_tags`: many-to-many relation with cascading foreign keys.
- `collections`: unique display name and Unicode case-folded key; a note belongs to zero or one collection.
- `notes_fts`: FTS5 title/content index, synchronized by insert/update/delete triggers.
- `schema_migrations`: applied migration numbers and timestamps.

Foreign keys are enabled on every connection. Initialization is idempotent, creates the data directory as needed, and applies migrations transactionally. The application refuses a database with a migration version newer than it supports. It does not automatically repair, replace, or delete database files.

## Search and exports

Search tokenizes input into literal words and joins those terms with FTS5 `AND`, so users cannot inject FTS operators. Results are ranked by FTS5 relevance. Markdown exports preserve the body and add a title heading; plain-text exports use a title underline. Individual exports refuse an existing target. Bulk exports preflight collisions and use exclusive file creation.

## V1 limits

V1 stores one database per user profile and supports local notes, tags, one collection per note, pinning, search, and file exports. It does not implement tasks, sync, accounts, collaboration, plugins, AI, or network services. The editor is in-app; there is no external-editor integration. No automatic backup/restore workflow is provided yet, so users should back up `notch.db` before moving or replacing it.
