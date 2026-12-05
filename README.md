# NOTCH

NOTCH is a keyboard-first terminal workspace for capturing, organizing, and retrieving personal notes. The full-screen Textual interface and direct Typer commands use the same Python core and SQLite database.

## Requirements

- Supported at runtime: macOS, Windows, and Linux (including WSL)
- Python 3.11 or newer
- SQLite with FTS5 enabled (the application checks this during database initialization)

## Install a stable release

On macOS, Linux, or WSL, install the latest stable GitHub release with:

```sh
curl -fsSL https://raw.githubusercontent.com/ankush-exe/notch/main/install.sh | sh
```

In Windows PowerShell, use:

```powershell
irm https://raw.githubusercontent.com/ankush-exe/notch/main/install.ps1 | iex
```

The installers require Python 3.11 or newer with SQLite FTS5. They create an isolated environment under the user's home directory, install the `notch` command in `~/.local/bin` (Windows: `%USERPROFILE%\.local\bin`), and never need administrator privileges. Re-running the command upgrades to the latest stable release. The installers validate the official GitHub release metadata, source archive checksum, package name, and version before installing it. They keep prior environments so a failed upgrade leaves the previous version available.

The repository does not yet have a published stable release. The command will become usable after V2 is merged and a stable GitHub release is published with a matching `v0.2.0` tag, `notch-0.2.0.tar.gz` source archive, and `SHA256SUMS` file. To prepare those assets from the merged release commit:

```sh
python -m pip install -c requirements-dev.lock build
python -m build --sdist
python -c 'import hashlib,pathlib; p=pathlib.Path("dist/notch-0.2.0.tar.gz"); print(hashlib.sha256(p.read_bytes()).hexdigest(), p.name)' > dist/SHA256SUMS
```

Upload both files to the GitHub release for `v0.2.0`. Do not publish a prerelease if you want the installer to find it.

If the command is not found after installation, open a new terminal. The installers add `~/.local/bin` to the user's shell startup file or user PATH when needed. For a current POSIX shell, run `export PATH="$HOME/.local/bin:$PATH"`; in PowerShell, restart the terminal or add `$HOME\.local\bin` to the user PATH.

If Python is not detected, install Python 3.11+ and rerun the installer. On macOS/Linux, select a specific interpreter with `NOTCH_PYTHON=/path/to/python3.11` before running `install.sh`. If installation reports missing FTS5, use a Python distribution whose SQLite build includes FTS5. Network errors can be retried; the installers do not switch the active version until the new environment passes validation.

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

Uninstalling does not remove notes or configuration. You can also remove the marked NOTCH PATH block from your shell startup file; on Windows, remove `~/.local/bin` from the user PATH only if no other command there needs it. NOTCH stores data outside its install directory: macOS `~/Library/Application Support/NOTCH/notch.db`, Windows `%APPDATA%/NOTCH/notch.db`, and Linux `$XDG_DATA_HOME/notch/notch.db` or `~/.local/share/notch/notch.db`. Remove those files separately only if you intend to delete your notes.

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

NOTCH is licensed under the MIT License. See [LICENSE](LICENSE) for the full license text.
