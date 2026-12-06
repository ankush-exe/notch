#!/bin/sh
set -eu

repository="ankush-exe/shiori"
release_api="https://api.github.com/repos/$repository/releases/latest"
install_root="${HOME:?HOME must be set}/.local/opt/notch"
user_bin="${HOME:?HOME must be set}/.local/bin"
activated=0
new_env=""
temporary_dir=""
current_link=""
launcher_temp=""
shiori_launcher_temp=""

fail() {
    printf 'SHIORI installer: %s\n' "$1" >&2
    exit 1
}

usage() {
    cat <<'EOF'
Install or upgrade the latest stable SHIORI GitHub release.

Usage:
  install.sh

Optional environment:
  SHIORI_PYTHON  Python 3.11+ executable to use.
EOF
}

if [ "$#" -gt 0 ]; then
    if [ "$#" -eq 1 ] && [ "$1" = "--help" ]; then
        usage
        exit 0
    fi
    usage >&2
    fail "unexpected arguments"
fi

system_name=$(uname -s)
case "$system_name" in
    Darwin|Linux) ;;
    MINGW*|MSYS*|CYGWIN*)
        fail "run install.ps1 from PowerShell on Windows; install.sh supports macOS and Linux/WSL"
        ;;
    *)
        fail "unsupported operating system: $system_name (supported: macOS and Linux/WSL)"
        ;;
esac

command -v curl >/dev/null 2>&1 || fail "curl is required"
command -v mktemp >/dev/null 2>&1 || fail "mktemp is required"

python_bin=""
if [ -n "${SHIORI_PYTHON:-${NOTCH_PYTHON:-}}" ]; then
    selected_python=${SHIORI_PYTHON:-${NOTCH_PYTHON:-}}
    if command -v "$selected_python" >/dev/null 2>&1 && "$selected_python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
        python_bin=$(command -v "$selected_python")
    else
        fail "SHIORI_PYTHON must point to Python 3.11 or newer"
    fi
else
    for candidate in python3.14 python3.13 python3.12 python3.11 python3; do
        if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
            python_bin=$(command -v "$candidate")
            break
        fi
    done
fi
[ -n "$python_bin" ] || fail "Python 3.11 or newer is required; install it and rerun this command"

if ! "$python_bin" -c 'import sqlite3; c=sqlite3.connect(":memory:"); c.execute("CREATE VIRTUAL TABLE temp.notch_fts_check USING fts5(value)"); c.close()' >/dev/null 2>&1; then
    fail "Python was built without SQLite FTS5 support; install a Python distribution with FTS5 enabled"
fi

launcher="$user_bin/notch"
shiori_launcher="$user_bin/shiori"
if [ -L "$launcher" ]; then
    fail "$launcher is a symlink; move it aside before installing NOTCH"
fi
if [ -e "$launcher" ] && ! grep -Fq '# NOTCH-MANAGED-LAUNCHER v1' "$launcher" 2>/dev/null; then
    fail "$launcher already exists and is not managed by this installer; move it aside before installing SHIORI"
fi
if [ -L "$shiori_launcher" ] || { [ -e "$shiori_launcher" ] && ! grep -Fq '# SHIORI-MANAGED-LAUNCHER v1' "$shiori_launcher" 2>/dev/null; }; then
    fail "$shiori_launcher already exists and is not managed by this installer; move it aside before installing SHIORI"
fi
managed_marker="$install_root/.notch-managed"
if [ -L "$install_root" ]; then
    fail "$install_root is a symlink; move it aside before installing NOTCH"
fi
if [ -e "$install_root" ]; then
    if [ -f "$managed_marker" ]; then
        marker=$(cat "$managed_marker")
        [ "$marker" = "$repository managed-install-v1" ] || [ "$marker" = "ankush-exe/notch managed-install-v1" ] || fail "$install_root has an unrecognized application marker; refusing to modify it"
    elif [ -n "$(ls -A "$install_root" 2>/dev/null)" ]; then
        fail "$install_root already contains files and is not managed by this installer; move it aside before installing NOTCH"
    fi
fi
if { [ -e "$install_root/current" ] || [ -L "$install_root/current" ]; } && [ ! -L "$install_root/current" ]; then
    fail "$install_root/current is not a NOTCH-managed symlink; refusing to replace it"
fi
if [ -L "$install_root/current" ]; then
    current_target=$(readlink "$install_root/current")
    case "$current_target" in
        "$install_root"/venv-*) { [ -x "$current_target/bin/notch" ] || [ -x "$current_target/bin/shiori" ]; } || fail "the current application version is incomplete; refusing to replace it" ;;
        *) fail "$install_root/current points outside the managed install; refusing to replace it" ;;
    esac
fi

temporary_dir=$(mktemp -d "${TMPDIR:-/tmp}/notch-install.XXXXXX") || fail "could not create a temporary directory"
cleanup() {
    result=$?
    if [ "$activated" -ne 1 ] && [ -n "$new_env" ] && [ -d "$new_env" ]; then
        rm -rf "$new_env"
    fi
    [ -z "$current_link" ] || rm -f "$current_link"
    [ -z "$launcher_temp" ] || rm -f "$launcher_temp"
    [ -z "$shiori_launcher_temp" ] || rm -f "$shiori_launcher_temp"
    if [ -n "$temporary_dir" ] && [ -d "$temporary_dir" ]; then
        rm -rf "$temporary_dir"
    fi
    exit "$result"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

printf 'Checking the latest stable SHIORI release…\n'
release_json="$temporary_dir/release.json"
if ! http_status=$(curl --silent --show-error --location --retry 3 --retry-delay 1 --output "$release_json" --write-out '%{http_code}' "$release_api"); then
    fail "could not contact GitHub; check your network connection and try again"
fi
case "$http_status" in
    200) ;;
    404) fail "no stable GitHub release is published yet; publish a stable release with the documented source archive and SHA256SUMS assets, then retry" ;;
    403) fail "GitHub rate-limited the release lookup; wait a few minutes and retry" ;;
    *) fail "GitHub release lookup returned HTTP $http_status" ;;
esac

release_meta="$temporary_dir/release-meta.txt"
if ! "$python_bin" - "$release_json" "$repository" > "$release_meta" <<'PY'
import json
import re
import sys

path, repository = sys.argv[1:]
try:
    with open(path, encoding="utf-8") as stream:
        release = json.load(stream)
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("GitHub did not return a stable release")
    tag = release.get("tag_name", "")
    match = re.fullmatch(r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", tag)
    if not match:
        raise ValueError("release tag is not a stable semantic version")
    version = ".".join(match.groups())
    expected_names = {f"shiori-{version}.tar.gz", "SHA256SUMS"}
    assets = {asset.get("name"): asset.get("browser_download_url", "") for asset in release.get("assets", [])}
    if not expected_names.issubset(assets):
        raise ValueError("release is missing shiori-<version>.tar.gz or SHA256SUMS")
    base = f"https://github.com/{repository}/releases/download/{tag}/"
    archive_name = f"shiori-{version}.tar.gz"
    archive_url = assets[archive_name]
    sums_url = assets["SHA256SUMS"]
    if archive_url != base + archive_name or sums_url != base + "SHA256SUMS":
        raise ValueError("release assets are not hosted at the official SHIORI release URL")
    print("\t".join((tag, version, archive_url, sums_url)))
except Exception as exc:
    print(f"SHIORI installer: invalid GitHub release metadata: {exc}", file=sys.stderr)
    sys.exit(1)
PY
then
    fail "the latest GitHub release is not ready for installation"
fi
IFS="$(printf '\t')" read -r release_tag release_version archive_url sums_url < "$release_meta"

archive="$temporary_dir/shiori-$release_version.tar.gz"
sums="$temporary_dir/SHA256SUMS"
printf 'Downloading SHIORI %s…\n' "$release_version"
if ! curl --fail --silent --show-error --location --retry 3 --retry-delay 1 "$archive_url" --output "$archive"; then
    fail "could not download the SHIORI source archive"
fi
if ! curl --fail --silent --show-error --location --retry 3 --retry-delay 1 "$sums_url" --output "$sums"; then
    fail "could not download the release checksum manifest"
fi

if ! "$python_bin" - "$archive" "$sums" "$release_version" <<'PY'
import hashlib
import re
import sys
import tarfile
import tomllib
from pathlib import PurePosixPath

archive_path, sums_path, expected_version = sys.argv[1:]
archive_name = f"shiori-{expected_version}.tar.gz"
try:
    with open(sums_path, encoding="utf-8") as stream:
        entries = [line.strip() for line in stream if line.strip()]
    matches = [
        re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?" + re.escape(archive_name), line)
        for line in entries
    ]
    matches = [match for match in matches if match]
    if len(matches) != 1:
        raise ValueError("SHA256SUMS must contain exactly one checksum for the SHIORI source archive")
    expected_hash = matches[0].group(1).lower()
    hasher = hashlib.sha256()
    with open(archive_path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    if hasher.hexdigest() != expected_hash:
        raise ValueError("source archive SHA-256 does not match SHA256SUMS")

    root = f"shiori-{expected_version}"
    with tarfile.open(archive_path, "r:gz") as tar:
        members = tar.getmembers()
        for member in members:
            member_path = PurePosixPath(member.name)
            if "\\" in member.name or member_path.is_absolute() or ".." in member_path.parts or not member_path.parts or member_path.parts[0] != root:
                raise ValueError("source archive contains an unexpected path")
            if member.issym() or member.islnk():
                raise ValueError("source archive contains an unexpected link")
        files = {member.name: member for member in members if member.isfile()}
        init_name = f"{root}/shiori/__init__.py"
        project_name = f"{root}/pyproject.toml"
        if init_name not in files or project_name not in files:
            raise ValueError("source archive does not contain the SHIORI Python project")
        init_stream = tar.extractfile(files[init_name])
        project_stream = tar.extractfile(files[project_name])
        if init_stream is None or project_stream is None:
            raise ValueError("source archive is incomplete")
        init_text = init_stream.read().decode("utf-8")
        version_match = re.search(r"^__version__\s*=\s*['\"]([^'\"]+)['\"]", init_text, re.MULTILINE)
        if not version_match or version_match.group(1) != expected_version:
            raise ValueError("source package version does not match the GitHub release tag")
        project = tomllib.loads(project_stream.read().decode("utf-8"))
        if project.get("project", {}).get("name") != "shiori":
            raise ValueError("source archive package name is not SHIORI")
        if project.get("project", {}).get("requires-python") != ">=3.11":
            raise ValueError("source archive Python requirement differs from the installer requirement")
except Exception as exc:
    print(f"SHIORI installer: release validation failed: {exc}", file=sys.stderr)
    sys.exit(1)
PY
then
    fail "release validation failed; no application code was installed"
fi

run_id=$(date '+%Y%m%d%H%M%S').$$
new_env="$install_root/venv-$release_version-$run_id"
current_link="$install_root/.current-$run_id"
launcher_temp="$user_bin/.notch-$run_id"
shiori_launcher_temp="$user_bin/.shiori-$run_id"
mkdir -p "$install_root" "$user_bin" || fail "could not create the user install directories"

printf 'Creating an isolated Python environment…\n'
if ! "$python_bin" -m venv "$new_env"; then
    fail "could not create a virtual environment with $python_bin"
fi
if ! "$new_env/bin/python" -m pip install --disable-pip-version-check --no-input "$archive"; then
    fail "package installation failed; the existing NOTCH installation was left active"
fi
if ! (
    cd "$temporary_dir"
    "$new_env/bin/python" - "$release_version" <<'PY'
import sqlite3
import sys
import shiori

expected = sys.argv[1]
if shiori.__version__ != expected:
    raise SystemExit(f"installed SHIORI {shiori.__version__} does not match release {expected}")
connection = sqlite3.connect(":memory:")
connection.execute("CREATE VIRTUAL TABLE temp.notch_fts_check USING fts5(value)")
connection.close()
PY
); then
    fail "installed application validation failed; the existing NOTCH installation was left active"
fi

cat > "$launcher_temp" <<'EOF'
#!/bin/sh
# NOTCH-MANAGED-LAUNCHER v1
exec "${HOME:?HOME must be set}/.local/opt/notch/current/bin/shiori" "$@"
EOF
cat > "$shiori_launcher_temp" <<'EOF'
#!/bin/sh
# SHIORI-MANAGED-LAUNCHER v1
exec "${HOME:?HOME must be set}/.local/opt/notch/current/bin/shiori" "$@"
EOF
chmod 755 "$launcher_temp"
chmod 755 "$shiori_launcher_temp"
ln -s "$new_env" "$current_link" || fail "could not prepare the version switch"
printf '%s\n' "$repository managed-install-v1" > "$managed_marker"
if ! "$python_bin" - "$current_link" "$install_root/current" <<'PY'
import os
import sys

os.replace(sys.argv[1], sys.argv[2])
PY
then
    fail "could not activate the new version; the existing NOTCH installation remains active"
fi
activated=1
if ! mv -f "$launcher_temp" "$launcher"; then
    fail "NOTCH was upgraded but the launcher could not be updated at $launcher"
fi

path_config=""
case "${SHELL##*/}" in
    zsh) path_config="$HOME/.zshrc" ;;
    bash)
        if [ "$system_name" = "Darwin" ]; then
            path_config="$HOME/.bash_profile"
        else
            path_config="$HOME/.bashrc"
        fi
        ;;
    fish) path_config="$HOME/.config/fish/config.fish" ;;
    *) path_config="$HOME/.profile" ;;
esac
case ":${PATH:-}:" in
    *":$user_bin:"*) ;;
    *)
        if ! grep -Fq '# >>> NOTCH PATH >>>' "$path_config" 2>/dev/null; then
            mkdir -p "$(dirname "$path_config")"
            if [ "${SHELL##*/}" = "fish" ]; then
                cat >> "$path_config" <<'EOF'

# >>> NOTCH PATH >>>
fish_add_path "$HOME/.local/bin"
# <<< NOTCH PATH <<<
EOF
            else
                cat >> "$path_config" <<'EOF'

# >>> NOTCH PATH >>>
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) export PATH="$HOME/.local/bin:$PATH" ;;
esac
# <<< NOTCH PATH <<<
EOF
            fi
        fi
        if [ "${SHELL##*/}" = "fish" ]; then
            printf 'Added %s to %s. Open a new shell or run: fish_add_path "%s"\n' "$user_bin" "$path_config" "$user_bin"
        else
            printf 'Added %s to %s. Open a new shell or run: export PATH="$HOME/.local/bin:$PATH"\n' "$user_bin" "$path_config"
        fi
        ;;
esac

mv -f "$shiori_launcher_temp" "$shiori_launcher" || fail "SHIORI was upgraded but the launcher could not be updated at $shiori_launcher"
printf 'SHIORI %s is installed. Run: shiori (or notch for compatibility)\n' "$release_version"
printf 'Your notes and database were not changed; existing NOTCH data remains in use.\n'
