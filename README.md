# NOTCH

NOTCH is a keyboard-first terminal workspace for capturing, organizing, and retrieving personal notes. The full-screen Textual interface and direct Typer commands use the same Python core and SQLite database.

## Requirements and platform support

- The Python package requires Python 3.11 or newer (`requires-python = ">=3.11"`).
- NOTCH requires SQLite with FTS5 enabled; the application checks this when it initializes the database.
- `install.sh` targets macOS, Linux, and WSL. `install.ps1` targets Windows PowerShell. These installer targets are separate from the Python package's version requirement; the project does not declare a tested operating-system matrix.

## Install a stable release

On macOS, Linux, or WSL, install the latest stable GitHub release with:

```sh
curl -fsSL https://raw.githubusercontent.com/ankush-exe/notch/main/install.sh | sh
```

In Windows PowerShell, use:

```powershell
irm https://raw.githubusercontent.com/ankush-exe/notch/main/install.ps1 | iex
```

The installers require Python 3.11 or newer with SQLite FTS5. They create a per-version environment and a `notch` launcher without administrator privileges. On macOS/Linux/WSL, environments are under `~/.local/opt/notch` and the launcher is `~/.local/bin/notch`. On Windows, environments are under `%LOCALAPPDATA%\Programs\NOTCH` and the launcher is `%USERPROFILE%\.local\bin\notch.cmd`. Re-running the installer upgrades to the latest stable release. Both installers validate the release metadata, source archive checksum, package name, and version before activation. Previous environments are retained so a failed upgrade leaves the active version available.

The stable [v0.2.0 release](https://github.com/ankush-exe/notch/releases/tag/v0.2.0) includes `notch-0.2.0.tar.gz` and `SHA256SUMS`. The installers select the latest stable GitHub release and verify the archive before installation.

If the command is not found after installation, open a new terminal. The POSIX installer adds `~/.local/bin` to the active shell startup file when needed; you can add it to the current POSIX shell with `export PATH="$HOME/.local/bin:$PATH"`. The Windows installer adds `%USERPROFILE%\.local\bin` to the user PATH when needed; open a new terminal afterward.

If Python is not detected, install Python 3.11+ and rerun the installer. On macOS/Linux/WSL, select a specific interpreter with `NOTCH_PYTHON=/path/to/python3.11` before running `install.sh`. If installation reports missing FTS5, use a Python distribution whose SQLite build includes FTS5. The installers do not switch the active version until the new environment passes validation.

To uninstall the application, remove only the managed program and launcher. On macOS/Linux:

```sh
rm -f "$HOME/.local/bin/notch"
rm -rf "$HOME/.local/opt/notch"
```

On Windows PowerShell:

```powershell
Remove-Item "$HOME\.local\bin\notch.cmd" -ErrorAction SilentlyContinue
Remove-Item "$env:LOCALAPPDATA\Programs\NOTCH" -Recurse -Force -ErrorAction SilentlyContinue
```

Uninstalling does not remove notes, databases, or configuration. The commands above remove only the application and launcher. NOTCH stores data separately: macOS `~/Library/Application Support/NOTCH/notch.db`, Windows `%APPDATA%/NOTCH/notch.db`, and Linux/WSL `$XDG_DATA_HOME/notch/notch.db` or `~/.local/share/notch/notch.db`. Remove the database separately only if you intend to delete your notes. You may also remove the marked NOTCH PATH block from your POSIX shell startup file or remove `%USERPROFILE%\.local\bin` from the Windows user PATH if no other commands use it.

## Install for development

From the repository root:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -c requirements-dev.lock -e '.[dev]'
```

In Windows PowerShell, from the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -c requirements-dev.lock -e ".[dev]"
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, then activate the environment. The setting applies only to the current process.

Run the application with `notch`. The first launch initializes the database.

## Quick capture and CLI

```sh
notch add "Learn Docker networking"
notch add --title "React hooks" --content "Study useEffect and useMemo"
notch folder "Programming"
notch add "Python" --parent FOLDER_ID
notch list
notch search "docker networking tag:work"
notch open NOTE_ID
notch edit NOTE_ID --title "New title" --content "Updated Markdown"
notch delete NOTE_ID                 # asks for confirmation
notch pin NOTE_ID
notch unpin NOTE_ID
```

`notch edit NOTE_ID` without field options opens the note in the TUI editor. Delete without an interactive terminal requires `--yes`. Add tags and collections with `notch tag NOTE_ID work` and `notch collect NOTE_ID projects`; list available names with `notch collections`. Filter using `notch list --tag work` or `notch list --collection projects`. `notch search` accepts `tag:NAME` and `collection:NAME` filters alongside text.

Export without overwriting existing files:

```sh
notch export NOTE_ID --format markdown --output ./note.md
notch export NOTE_ID --format text --output ./note.txt
notch export --all --output ./notch-export --format markdown
```

Use `notch --help` or `notch COMMAND --help` for all options. `notch --version` prints the installed version.

## TUI keys

The TUI has two panes: a workspace explorer and a Markdown editor. Mouse input is disabled.

- `j` / `k` or arrows: move through visible tree items; `gg` / `G`: first / last item
- `h`: collapse an expanded item or move to its parent; `l`: expand or move into a child
- `Enter`: open a note or expand/collapse a folder
- `n`: create a note inline; `f`: create a folder inline; `r`: rename inline. Enter confirms and Esc cancels.
- `d`: start deleting the selected item and its descendants; `y` or Enter confirms, Esc cancels
- `/`: search all notes; Enter shows results and Esc clears search
- `Tab`: switch between explorer and editor; `Shift+Tab` in the editor focuses the title
- `Ctrl+S`: save editor changes; `q`: quit

Explorer shortcuts stay inactive while typing in the title or Markdown content.

## Data and safety

NOTCH keeps its database outside the source tree. Default locations:

- macOS: `~/Library/Application Support/NOTCH/notch.db`
- Windows: `%APPDATA%/NOTCH/notch.db`
- Linux and other Unix: `$XDG_DATA_HOME/notch/notch.db` or `~/.local/share/notch/notch.db`

For the TUI, pass `notch --db PATH`. For commands, pass `--db PATH`, for example `notch list --db ./scratch.db`. Tests always use temporary databases. Database schema changes are versioned and applied transactionally without dropping existing data. Migration 002 creates a default workspace and registers each existing note as a root node while preserving its ID, Markdown, timestamps, tags, collections, pins, and FTS index. Deleting a node removes its subtree after explicit confirmation. Exports use exclusive file creation and refuse to overwrite.

## Tests

```sh
python -m pytest
```

The suite covers V1 migration and rollback, hierarchy rules, cycle prevention, moving and reordering nodes, subtree deletion, metadata, filtered FTS search, existing CLI features, and keyboard-driven TUI flows.

## Architecture

See [docs/architecture.md](docs/architecture.md) for the module boundaries, V2 schema, migration approach, and retained V1 features.

## License

NOTCH is licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) for the full license text.
