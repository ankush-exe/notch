$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$Repository = 'ankush-exe/shiori'
$ApiUrl = "https://api.github.com/repos/$Repository/releases/latest"
$InstallRoot = Join-Path $env:LOCALAPPDATA 'Programs\NOTCH'
$UserBin = Join-Path $env:USERPROFILE '.local\bin'
$TemporaryRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("shiori-install-" + [guid]::NewGuid().ToString('N'))
$NewEnvironment = $null
$Activated = $false
$LauncherTemp = $null
$ShioriLauncherTemp = $null
$CurrentTemp = $null

function Stop-Install([string]$Message) {
    throw "SHIORI installer: $Message"
}

function Get-CompatiblePython {
    $candidates = @()
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        foreach ($minor in @('3.14', '3.13', '3.12', '3.11')) {
            $candidates += [pscustomobject]@{ Command = $py.Source; Prefix = "-$minor" }
        }
    }
    foreach ($name in @('python3.14', 'python3.13', 'python3.12', 'python3.11', 'python3', 'python')) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { $candidates += [pscustomobject]@{ Command = $command.Source; Prefix = '' } }
    }

    foreach ($candidate in $candidates) {
        $launcher = $candidate.Command
        $launcherArgs = @()
        if ($candidate.Prefix) { $launcherArgs = @($candidate.Prefix) }
        try {
            $output = & $launcher @launcherArgs -c 'import sys; print(sys.executable); raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>$null
            if ($LASTEXITCODE -eq 0 -and $output) { return ([string]$output[-1]).Trim() }
        } catch { }
    }
    Stop-Install 'Python 3.11 or newer is required. Install Python for your user account, then rerun this script.'
}

function Invoke-ShioriPython([string]$Python, [string[]]$Arguments) {
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { Stop-Install "Python command failed: $($Arguments -join ' ')" }
}

try {
    if (-not $IsWindows -and $env:OS -ne 'Windows_NT') {
        Stop-Install 'install.ps1 is for Windows. Use install.sh on macOS or Linux.'
    }
    $Python = Get-CompatiblePython
    Invoke-ShioriPython -Python $Python -Arguments @('-c', 'import sqlite3; c=sqlite3.connect(":memory:"); c.execute("CREATE VIRTUAL TABLE temp.shiori_fts_check USING fts5(value)"); c.close()')

    $LauncherPath = Join-Path $UserBin 'notch.cmd'
    $ShioriLauncherPath = Join-Path $UserBin 'shiori.cmd'
    if (Test-Path $LauncherPath) {
        $existingLauncher = Get-Content -Raw -ErrorAction Stop $LauncherPath
        if ($existingLauncher -notmatch 'NOTCH-MANAGED-LAUNCHER v1') {
            Stop-Install "$LauncherPath already exists and is not managed by this installer; move it aside before installing SHIORI."
        }
    }

    foreach ($candidateLauncher in @($LauncherPath, $ShioriLauncherPath)) {
        if (Test-Path $candidateLauncher) {
            $content = Get-Content -Raw -ErrorAction Stop $candidateLauncher
            if ($content -notmatch 'NOTCH-MANAGED-LAUNCHER v1' -and $content -notmatch 'SHIORI-MANAGED-LAUNCHER v1') {
                Stop-Install "$candidateLauncher already exists and is not installer-managed."
            }
        }
    }

    Write-Host 'Checking the latest stable SHIORI release...'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    try {
        $release = Invoke-RestMethod -Uri $ApiUrl -Headers @{ Accept = 'application/vnd.github+json'; 'User-Agent' = 'SHIORI-Installer' }
    } catch {
        if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) {
            Stop-Install 'no stable GitHub release is published yet; publish a stable release with the documented source archive and SHA256SUMS assets, then retry.'
        }
        Stop-Install 'could not contact GitHub or read the latest release. Check your network connection and try again.'
    }

    if ($release.draft -or $release.prerelease -or $release.tag_name -notmatch '^v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$') {
        Stop-Install 'GitHub latest release is not a stable semantic version.'
    }
    $ReleaseTag = [string]$release.tag_name
    $ReleaseVersion = $ReleaseTag -replace '^v', ''
    $ArchiveName = "shiori-$ReleaseVersion.tar.gz"
    $assets = @{}
    foreach ($asset in $release.assets) { $assets[[string]$asset.name] = [string]$asset.browser_download_url }
    if (-not $assets.ContainsKey($ArchiveName) -or -not $assets.ContainsKey('SHA256SUMS')) {
        Stop-Install 'release is missing the versioned source archive or SHA256SUMS asset.'
    }
    $DownloadBase = "https://github.com/$Repository/releases/download/$ReleaseTag/"
    $ArchiveUrl = $DownloadBase + $ArchiveName
    $SumsUrl = $DownloadBase + 'SHA256SUMS'
    if ($assets[$ArchiveName] -cne $ArchiveUrl -or $assets['SHA256SUMS'] -cne $SumsUrl) {
        Stop-Install 'release assets are not hosted at the official SHIORI release URL.'
    }

    New-Item -ItemType Directory -Path $TemporaryRoot -Force | Out-Null
    $ArchivePath = Join-Path $TemporaryRoot $ArchiveName
    $SumsPath = Join-Path $TemporaryRoot 'SHA256SUMS'
    Write-Host "Downloading SHIORI $ReleaseVersion..."
    try {
        Invoke-WebRequest -Uri $ArchiveUrl -OutFile $ArchivePath -UseBasicParsing
        Invoke-WebRequest -Uri $SumsUrl -OutFile $SumsPath -UseBasicParsing
    } catch {
        Stop-Install 'download failed. Check your network connection and retry.'
    }

    $sumLines = @(Get-Content -LiteralPath $SumsPath)
    $checksumMatches = @($sumLines | Where-Object { $_ -match ('^([0-9a-fA-F]{64})\s+\*?' + [regex]::Escape($ArchiveName) + '$') })
    if ($checksumMatches.Count -ne 1) { Stop-Install 'SHA256SUMS must contain exactly one checksum for the source archive.' }
    $expectedHash = [regex]::Match($checksumMatches[0], '^([0-9a-fA-F]{64})').Groups[1].Value.ToLowerInvariant()
    $actualHash = (Get-FileHash -LiteralPath $ArchivePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -cne $expectedHash) { Stop-Install 'source archive SHA-256 does not match SHA256SUMS.' }

    $ValidatorPath = Join-Path $TemporaryRoot 'validate_release.py'
    @'
import re, sys, tarfile, tomllib
from pathlib import PurePosixPath

archive, version = sys.argv[1:]
root = f"shiori-{version}"
try:
    with tarfile.open(archive, "r:gz") as source:
        members = source.getmembers()
        for member in members:
            path = PurePosixPath(member.name)
            if "\\" in member.name or path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != root:
                raise ValueError("source archive contains an unexpected path")
            if member.issym() or member.islnk():
                raise ValueError("source archive contains an unexpected link")
        files = {item.name: item for item in members if item.isfile()}
        init = source.extractfile(files[f"{root}/shiori/__init__.py"]).read().decode("utf-8")
        project_text = source.extractfile(files[f"{root}/pyproject.toml"]).read().decode("utf-8")
    match = re.search(r"^__version__\s*=\s*['\"]([^'\"]+)['\"]", init, re.MULTILINE)
    project = tomllib.loads(project_text)
    if not match or match.group(1) != version:
        raise ValueError("source package version does not match the GitHub release tag")
    if project.get("project", {}).get("name") != "shiori":
        raise ValueError("source archive package name is not SHIORI")
    if project.get("project", {}).get("requires-python") != ">=3.11":
        raise ValueError("source archive Python requirement differs from the installer requirement")
except Exception as error:
    print(f"SHIORI installer: release validation failed: {error}", file=sys.stderr)
    raise SystemExit(1)
'@ | Set-Content -LiteralPath $ValidatorPath -Encoding UTF8
    Invoke-ShioriPython -Python $Python -Arguments @($ValidatorPath, $ArchivePath, $ReleaseVersion)

    $runId = (Get-Date -Format 'yyyyMMddHHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
    $NewEnvironment = Join-Path (Join-Path $InstallRoot 'versions') "venv-$ReleaseVersion-$runId"
    $currentFile = Join-Path $InstallRoot 'current.txt'
    $currentTemp = Join-Path $InstallRoot ".current-$runId.tmp"
    if (Test-Path $InstallRoot) {
        $managedMarker = Join-Path $InstallRoot '.notch-managed'
        if (Test-Path $managedMarker) {
            $marker = (Get-Content -Raw -LiteralPath $managedMarker).Trim()
            if ($marker -cne "$Repository managed-install-v1" -and $marker -cne 'ankush-exe/notch managed-install-v1') {
                Stop-Install "$InstallRoot has an unrecognized application marker; refusing to modify it."
            }
        } elseif (@(Get-ChildItem -LiteralPath $InstallRoot -Force).Count -gt 0) {
            Stop-Install "$InstallRoot already contains files and is not managed by this installer; move it aside before installing SHIORI."
        }
    }
    if (Test-Path $currentFile) {
        $currentItem = Get-Item -LiteralPath $currentFile -Force
        if ($currentItem.PSIsContainer -or ($currentItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            Stop-Install "$currentFile is not a regular application version pointer; refusing to replace it."
        }
    }
    New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $InstallRoot '.notch-managed') -Value "$Repository managed-install-v1" -Encoding ASCII
    New-Item -ItemType Directory -Path (Join-Path $InstallRoot 'versions') -Force | Out-Null
    New-Item -ItemType Directory -Path $NewEnvironment -Force | Out-Null
    Write-Host 'Creating an isolated Python environment...'
    Invoke-ShioriPython -Python $Python -Arguments @('-m', 'venv', $NewEnvironment)
    Write-Host 'Installing SHIORI and its dependencies...'
    $venvPython = Join-Path $NewEnvironment 'Scripts\python.exe'
    Invoke-ShioriPython -Python $venvPython -Arguments @('-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', $ArchivePath)
    Push-Location $TemporaryRoot
    try {
        Invoke-ShioriPython -Python $venvPython -Arguments @('-c', "import sqlite3, shiori; assert shiori.__version__ == '$ReleaseVersion'; c=sqlite3.connect(':memory:'); c.execute('CREATE VIRTUAL TABLE temp.shiori_fts_check USING fts5(value)'); c.close()")
    } finally {
        Pop-Location
    }

    New-Item -ItemType Directory -Path $UserBin -Force | Out-Null
    $launcherTemp = Join-Path $UserBin ".notch-$runId.cmd"
    $ShioriLauncherTemp = Join-Path $UserBin ".shiori-$runId.cmd"
    @'
@echo off
rem NOTCH-MANAGED-LAUNCHER v1
set "NOTCH_INSTALL_ROOT=%LOCALAPPDATA%\Programs\NOTCH"
set "NOTCH_VERSION="
set /p NOTCH_VERSION=<"%NOTCH_INSTALL_ROOT%\current.txt"
if not defined NOTCH_VERSION (
  echo NOTCH: installation pointer is missing. Re-run the installer. 1>&2
  exit /b 1
)
"%NOTCH_INSTALL_ROOT%\versions\%NOTCH_VERSION%\Scripts\shiori.exe" %*
'@ | Set-Content -LiteralPath $launcherTemp -Encoding ASCII
    @'
@echo off
rem SHIORI-MANAGED-LAUNCHER v1
set "NOTCH_INSTALL_ROOT=%LOCALAPPDATA%\Programs\NOTCH"
set "NOTCH_VERSION="
set /p NOTCH_VERSION=<"%NOTCH_INSTALL_ROOT%\current.txt"
if not defined NOTCH_VERSION (
  echo SHIORI: installation pointer is missing. Re-run the installer. 1>&2
  exit /b 1
)
"%NOTCH_INSTALL_ROOT%\versions\%NOTCH_VERSION%\Scripts\shiori.exe" %*
'@ | Set-Content -LiteralPath $ShioriLauncherTemp -Encoding ASCII
    $pointerName = Split-Path -Leaf $NewEnvironment
    Set-Content -LiteralPath $currentTemp -Value $pointerName -Encoding ASCII
    if (Test-Path $currentFile) {
        [IO.File]::Replace($currentTemp, $currentFile, $null)
    } else {
        [IO.File]::Move($currentTemp, $currentFile)
    }
    $Activated = $true
    Move-Item -LiteralPath $launcherTemp -Destination $LauncherPath -Force
    Move-Item -LiteralPath $ShioriLauncherTemp -Destination $ShioriLauncherPath -Force

    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $pathEntries = @($userPath -split ';' | Where-Object { $_ })
    if (-not ($pathEntries | Where-Object { $_.TrimEnd('\') -ieq $UserBin.TrimEnd('\') })) {
        [Environment]::SetEnvironmentVariable('Path', (($pathEntries + $UserBin) -join ';'), 'User')
        Write-Host "Added $UserBin to your user PATH. Open a new terminal to use the shiori command."
    }
    Write-Host "SHIORI $ReleaseVersion is installed. Open a new terminal and run: shiori (or notch for compatibility)"
    Write-Host 'Your notes and database were not changed; existing NOTCH data remains in use.'
} catch {
    if ($_.Exception.Message -like 'SHIORI installer:*') { [Console]::Error.WriteLine($_.Exception.Message) }
    else { [Console]::Error.WriteLine("SHIORI installer: $($_.Exception.Message)") }
    exit 1
} finally {
    if (-not $Activated -and $NewEnvironment -and (Test-Path $NewEnvironment)) {
        Remove-Item -LiteralPath $NewEnvironment -Recurse -Force -ErrorAction SilentlyContinue
    }
    if ($ShioriLauncherTemp -and (Test-Path $ShioriLauncherTemp)) {
        Remove-Item -LiteralPath $ShioriLauncherTemp -Force -ErrorAction SilentlyContinue
    }
    if ($LauncherTemp -and (Test-Path $LauncherTemp)) {
        Remove-Item -LiteralPath $LauncherTemp -Force -ErrorAction SilentlyContinue
    }
    if ($CurrentTemp -and (Test-Path $CurrentTemp)) {
        Remove-Item -LiteralPath $CurrentTemp -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path $TemporaryRoot) {
        Remove-Item -LiteralPath $TemporaryRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
