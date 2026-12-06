from __future__ import annotations

import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from shiori.core.notes import create_note, get_note, set_pinned
from shiori.core.search import search_notes
from shiori.core.tree import create_folder, create_workspace
from shiori.db import database as database_module
from shiori.db.database import Database, default_db_path, get_database


ROOT = Path(__file__).resolve().parents[1]


def test_shiori_is_the_only_cli_entry_point():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["name"] == "shiori"
    assert project["project"]["scripts"] == {"shiori": "shiori.main:main"}


def _set_linux_data_root(monkeypatch, root: Path) -> tuple[Path, Path]:
    monkeypatch.setattr(database_module.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(root))
    return root / "notch" / "notch.db", root / "shiori" / "notch.db"


def test_legacy_database_is_selected_and_reused_without_creating_new_database(monkeypatch, tmp_path):
    old_path, new_path = _set_linux_data_root(monkeypatch, tmp_path / "xdg")
    legacy = Database(old_path)
    legacy.initialize()
    workspace = create_workspace("Personal", db=legacy)
    folder = create_folder("Archive", workspace_id=workspace.id, db=legacy)
    note = create_note(
        "Preserved", "NOTCH Markdown stays intact", db=legacy,
        tags=["important"], collection="memories", parent_id=folder.id,
        workspace_id=workspace.id,
    )
    pinned = set_pinned(note.id, True, db=legacy)

    selected = get_database()
    assert selected.path == old_path
    preserved = get_note(note.id, db=selected)
    assert (preserved.title, preserved.content, preserved.created_at, preserved.updated_at) == (
        pinned.title, pinned.content, pinned.created_at, pinned.updated_at
    )
    assert preserved.tags == ("important",)
    assert preserved.collection == "memories"
    assert preserved.pinned_at is not None
    assert preserved.path == "Personal / Archive / Preserved"
    matches = search_notes("Markdown", db=selected)
    assert [item.id for item in matches] == [note.id]
    assert not new_path.exists()


@pytest.mark.parametrize(
    ("platform", "appdata", "expected_old", "expected_new"),
    [
        ("darwin", None, "Library/Application Support/NOTCH/notch.db", "Library/Application Support/SHIORI/notch.db"),
        ("win32", "C:/Users/test/AppData/Roaming", "C:/Users/test/AppData/Roaming/NOTCH/notch.db", "C:/Users/test/AppData/Roaming/SHIORI/notch.db"),
    ],
)
def test_legacy_location_candidates_cover_macos_and_windows(monkeypatch, tmp_path, platform, appdata, expected_old, expected_new):
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(database_module.sys, "platform", platform)
    if appdata:
        monkeypatch.setenv("APPDATA", appdata)
    legacy, current = database_module._data_dirs()
    assert (legacy / "notch.db").as_posix().endswith(expected_old)
    assert (current / "notch.db").as_posix().endswith(expected_new)


def test_multiple_database_locations_are_reported_without_guessing(monkeypatch, tmp_path):
    old_path, new_path = _set_linux_data_root(monkeypatch, tmp_path / "xdg")
    Database(old_path).initialize()
    Database(new_path).initialize()

    with pytest.raises(RuntimeError, match="both NOTCH and SHIORI") as exc:
        default_db_path()
    assert str(old_path) in str(exc.value)
    assert str(new_path) in str(exc.value)
    assert old_path.exists() and new_path.exists()


def test_invalid_existing_legacy_database_is_never_replaced(monkeypatch, tmp_path):
    old_path, new_path = _set_linux_data_root(monkeypatch, tmp_path / "xdg")
    old_path.parent.mkdir(parents=True)
    old_path.write_bytes(b"not a sqlite database")
    original = old_path.read_bytes()

    with pytest.raises(RuntimeError, match="Cannot safely open existing database|not a valid"):
        get_database()
    assert old_path.read_bytes() == original
    assert not new_path.exists()


def test_posix_installer_syntax():
    shell_executable = shutil.which("sh")
    if shell_executable is None:
        pytest.skip("POSIX shell is not installed on this runner")
    result = subprocess.run([shell_executable, "-n", str(ROOT / "install.sh")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_powershell_installer_syntax():
    powershell_executable = shutil.which("pwsh") or shutil.which("powershell")
    if powershell_executable is None:
        pytest.skip("PowerShell is not installed on this runner")
    installer = str(ROOT / "install.ps1").replace("'", "''")
    script = (
        f"$tokens = $null; $errors = $null; "
        f"[System.Management.Automation.Language.Parser]::ParseFile('{installer}', "
        "[ref]$tokens, [ref]$errors) | Out-Null; "
        "if ($errors.Count) { $errors | ForEach-Object { Write-Error $_ }; exit 1 }"
    )
    result = subprocess.run(
        [powershell_executable, "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_installer_release_identity_contract():
    shell = (ROOT / "install.sh").read_text(encoding="utf-8")
    powershell = (ROOT / "install.ps1").read_text(encoding="utf-8")
    for source in (shell, powershell):
        assert "ankush-exe/shiori" in source
        assert 'shiori-{version}.tar.gz' in source or 'shiori-$ReleaseVersion.tar.gz' in source
        assert "SHA256" in source
        assert '"project", {}).get("name") != "shiori"' in source
        assert "shiori.exe" in source or "bin/shiori" in source
    assert "$NotchLauncherPath = Join-Path $UserBin 'notch.cmd'" in powershell
    assert "NOTCH-MANAGED-LAUNCHER v1" in powershell and "Remove-Item -LiteralPath $NotchLauncherPath" in powershell
    assert 'notch_launcher="$user_bin/notch"' in shell
    assert "# NOTCH-MANAGED-LAUNCHER v1" in shell and 'rm -f "$notch_launcher"' in shell
    assert 'notch (for compatibility)' not in shell + powershell
