# NOTCH

NOTCH is a keyboard-first terminal workspace for capturing, organizing, and retrieving personal notes. The full-screen Textual interface and direct Typer commands use the same Python core and SQLite database.

## Requirements

- Python 3.11 or newer
- SQLite with FTS5 enabled (the application checks this during database initialization)

## Install for development

From the repository root:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -c requirements-dev.lock -e '.[dev]'
```

Run the application with `notch`. The first launch initializes the database.

## Quick capture and CLI

```sh
notch add "Learn Docker networking"
notch add --title "React hooks" --content "Study useEffect and useMemo"
notch list
notch search "docker networking"
notch open NOTE_ID
notch edit NOTE_ID --title "New title" --content "Updated Markdown"
notch delete NOTE_ID                 # asks for confirmation
notch pin NOTE_ID
notch unpin NOTE_ID
```

`notch edit NOTE_ID` without field options opens the note in the TUI editor. Delete without an interactive terminal requires `--yes`. Add tags and collections with `notch tag NOTE_ID work` and `notch collect NOTE_ID projects`; list available names with `notch collections`. Filter using `notch list --tag work` or `notch list --collection projects`.

Export without overwriting existing files:

```sh
notch export NOTE_ID --format markdown --output ./note.md
notch export NOTE_ID --format text --output ./note.txt
notch export --all --output ./notch-export --format markdown
```

Use `notch --help` or `notch COMMAND --help` for all options. `notch --version` prints the installed version.

## TUI keys

- `n`: new note
- `e`: edit the selected note
- `d`: open delete confirmation
- `/`: search
- `p`: pin or unpin the selected note
- `t`: add a tag; `r`: remove a tag
- `c`: assign a collection (submit a blank name to clear it)
- `Enter`: open the selected note or sidebar section
- `j` / `k` and arrow keys: move through focused lists
- `Ctrl+S`: save an edit
- `Esc`: cancel, return, or clear search; unsaved edits ask before discarding
- `q`: quit

Text fields receive ordinary typing keys without triggering navigation shortcuts.

## Data and safety

NOTCH keeps its database outside the source tree. Default locations:

- macOS: `~/Library/Application Support/NOTCH/notch.db`
- Windows: `%APPDATA%/NOTCH/notch.db`
- Linux and other Unix: `$XDG_DATA_HOME/notch/notch.db` or `~/.local/share/notch/notch.db`

For the TUI, pass `notch --db PATH`. For commands, pass `--db PATH`, for example `notch list --db ./scratch.db`. Tests always use temporary databases. Database schema changes are versioned and applied without dropping existing data. Exports use exclusive file creation and refuse to overwrite.

## Tests

```sh
python -m pytest
```

The suite covers database initialization and persistence, note operations, FTS synchronization and search, tags, collections, pinning, export collision behavior, CLI commands, and a Textual create/save interaction.

## Architecture

See [docs/architecture.md](docs/architecture.md) for the module boundaries, schema, migration approach, and V1 limits.

## License

NOTCH is licensed under the MIT License. See [LICENSE](LICENSE) for the full license text.
