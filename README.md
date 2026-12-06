# SHIORI 栞

**Your thoughts. Never lost.**

A keyboard-first terminal workspace for capturing, organizing and retrieving personal notes. SHIORI keeps Markdown notes, workspaces, folders, tags, collections and pins in a local SQLite database. The two-pane Textual interface and CLI use the same core services.

## Requirements and platform targets

- The Python package requires Python 3.11 or newer (`requires-python = ">=3.11"`).
- SQLite must have FTS5 enabled; the application checks it while initializing the database.
- `install.sh` targets macOS, Linux and WSL. `install.ps1` targets Windows PowerShell. These are installer targets, not a declaration that all platforms have been tested. This development environment has exercised macOS only; Linux, WSL and Windows still need host validation.

## Install a stable release

On macOS, Linux or WSL:

```sh
curl -fsSL https://raw.githubusercontent.com/ankush-exe/shiori/main/install.sh | sh
```

In Windows PowerShell:

```powershell
irm https://raw.githubusercontent.com/ankush-exe/shiori/main/install.ps1 | iex
```

Both scripts install into an isolated environment in a user-owned directory and do not require administrator privileges. They validate the stable GitHub release metadata, source archive SHA256, package name and version, and Python's SQLite FTS5 support before activation. On macOS/Linux/WSL, launchers are in `~/.local/bin`; Windows uses `%USERPROFILE%\.local\bin`. Open a new terminal if the installer added that directory to PATH.

On POSIX systems, set `SHIORI_PYTHON=/path/to/python3.11` to select an interpreter. `NOTCH_PYTHON` remains accepted as an upgrade compatibility variable. On Windows, the installer searches the Python launcher and user-installed Python commands for version 3.11 or newer.

The release must contain `shiori-<version>.tar.gz` and `SHA256SUMS`. Existing NOTCH managed environments are retained, and an unsuccessful install leaves the previous active version in place. The installer reuses the prior per-user application directory so it can upgrade an existing installation safely.

The currently published `v0.2.0` release is the legacy NOTCH release and contains `notch-0.2.0.tar.gz`. The SHIORI installers reject it because its archive and package identity do not match. A new, uniquely versioned stable SHIORI release with the required SHIORI archive and checksum must be published before a fresh install or installer upgrade can complete. The existing `v0.2.0` release and tag remain unchanged.

## Upgrade from NOTCH

Install SHIORI with the command above. Existing NOTCH commands and SHIORI use the same application and database resolver after upgrade. The installer keeps old version environments and does not move, overwrite or delete the database. The `notch` command remains installed as a compatibility alias and accepts the same arguments as `shiori`.

The legacy database filename remains `notch.db`. If a database is found at the previous NOTCH path, SHIORI continues using it. If both the old NOTCH path and new SHIORI path contain database files, startup stops and prints both locations; select one explicitly with `--db PATH`. It will not pick a database or merge files automatically. Schema migrations remain transactional.

## Install for development

On macOS, Linux or WSL:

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

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, then activate the environment. The setting applies only to the current process. Run `python -m pytest` for the tests and `python -m build` for the package build.

## CLI

```sh
shiori add "Learn Docker networking"
shiori add --title "React hooks" --content "Study useEffect and useMemo"
shiori folder "Programming"
shiori add "Python" --parent FOLDER_ID
shiori list
shiori search "docker networking tag:work"
shiori open NOTE_ID
shiori edit NOTE_ID --title "New title" --content "Updated Markdown"
shiori delete NOTE_ID                 # asks for confirmation
shiori pin NOTE_ID
shiori unpin NOTE_ID
shiori export NOTE_ID --format markdown --output ./note.md
shiori --help
shiori --version
```

`notch` invokes the same commands for compatibility. `shiori edit NOTE_ID` without field options opens the note in the TUI editor. Noninteractive deletion requires `--yes`. Add tags and collections with `shiori tag NOTE_ID work` and `shiori collect NOTE_ID projects`; list names with `shiori collections`. Filter with `shiori list --tag work` or `shiori list --collection projects`. Search supports `tag:NAME` and `collection:NAME` filters. Export refuses to overwrite existing files.

Pass `--db PATH` to either command to select a database explicitly, for example `shiori list --db ./scratch.db`.

## TUI keys

The TUI keeps a two-pane workspace explorer and Markdown editor. Mouse input is disabled.

- `j` / `k` or arrows: move through visible tree items; `gg` / `G`: first / last item
- `h`: collapse an expanded item or move to its parent; `l`: expand or move into a child
- `Enter`: open a note or expand/collapse a folder
- `n`: create a note inline; `f`: create a folder inline; `r`: rename inline. Enter confirms and Esc cancels.
- `d`: start deleting the selected item and descendants; `y` or Enter confirms, Esc cancels
- `/`: search all notes; Enter shows results and Esc clears search
- `Tab`: switch between explorer and editor; `Shift+Tab` in the editor focuses the title
- `Ctrl+S`: save editor changes; `q`: quit

Explorer shortcuts stay inactive while typing in the title or Markdown content.

## Database locations

SHIORI keeps notes outside the source tree and retains the `notch.db` filename.

| Platform | Existing NOTCH database | New SHIORI database |
| --- | --- | --- |
| macOS | `~/Library/Application Support/NOTCH/notch.db` | `~/Library/Application Support/SHIORI/notch.db` |
| Windows | `%APPDATA%\NOTCH\notch.db` | `%APPDATA%\SHIORI\notch.db` |
| Linux / WSL | `$XDG_DATA_HOME/notch/notch.db` or `~/.local/share/notch/notch.db` | `$XDG_DATA_HOME/shiori/notch.db` or `~/.local/share/shiori/notch.db` |

On first launch, SHIORI checks the legacy path before creating a database in the new path. A sole existing database is used in place. It does not move or recreate it. If both locations exist, choose the desired one with `--db PATH`.

## Uninstall

Uninstall removes application files and launchers only. It does not delete databases or notes. On macOS/Linux/WSL:

```sh
rm -f "$HOME/.local/bin/shiori" "$HOME/.local/bin/notch"
rm -rf "$HOME/.local/opt/notch"
```

On Windows PowerShell:

```powershell
Remove-Item "$HOME\.local\bin\shiori.cmd", "$HOME\.local\bin\notch.cmd" -ErrorAction SilentlyContinue
Remove-Item "$env:LOCALAPPDATA\Programs\NOTCH" -Recurse -Force -ErrorAction SilentlyContinue
```

The old application directory name is retained for upgrade compatibility. Remove database files separately only when you intend to permanently delete your notes. Remove the installer-managed PATH entry only if no other commands use that directory.

## Tests and architecture

```sh
python -m pytest
python -m build
```

The suite covers database migrations and rollback, hierarchy operations, filtered FTS search, CLI behavior, and keyboard-driven TUI flows. See [docs/architecture.md](docs/architecture.md) for module boundaries and schema details.

## License

SHIORI is licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
