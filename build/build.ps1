<#
.SYNOPSIS
    Builds SpoolmanSetup-<version>.exe.

.DESCRIPTION
    Downloads everything the installer bundles and puts it in out\stage:

      out\stage\python    Python (Windows "embeddable" build, includes SQLite) with pip
      out\stage\server    The official Spoolman release (server + web interface)
      out\stage\wheels    Every Python package Spoolman needs, so installing works offline
      out\stage\service   WinSW, which runs Spoolman as a Windows service, plus its config
      out\stage\tools     The setup and Spoolman Manager scripts

    Then compiles installer\Spoolman.iss with Inno Setup (if installed) into out\.

.EXAMPLE
    .\build\build.ps1
    .\build\build.ps1 -SpoolmanVersion 0.27.1 -InstallerRevision 2
#>
[CmdletBinding()]
param(
    # A Spoolman release tag such as "0.27.1", or "latest".
    [string]$SpoolmanVersion = "latest",
    # Must be a version python.org publishes an "embeddable package" for.
    [string]$PythonVersion = "3.13.17",
    [string]$WinSWVersion = "2.12.0",
    # Bump when you release a new installer for the same Spoolman version.
    [int]$InstallerRevision = 1,
    # Only prepare out\stage, don't compile the installer.
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # makes Invoke-WebRequest much faster in Windows PowerShell
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$RepoRoot  = Split-Path $PSScriptRoot -Parent
$OutDir    = Join-Path $RepoRoot "out"
$Downloads = Join-Path $OutDir "downloads"
$Stage     = Join-Path $OutDir "stage"

function Get-Download([string]$Url, [string]$FileName) {
    $path = Join-Path $Downloads $FileName
    if (-not (Test-Path $path)) {
        Write-Host "Downloading $Url"
        Invoke-WebRequest -Uri $Url -OutFile "$path.part" -UseBasicParsing
        Move-Item "$path.part" $path
    }
    return $path
}

function Invoke-Checked([string]$FilePath) {
    & $FilePath @args
    if ($LASTEXITCODE -ne 0) { throw "$FilePath $args failed with exit code $LASTEXITCODE" }
}

function Find-InnoSetup {
    $cmd = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($version in 7, 6) {
        foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, "$env:LOCALAPPDATA\Programs")) {
            if ($root -and (Test-Path "$root\Inno Setup $version\ISCC.exe")) { return "$root\Inno Setup $version\ISCC.exe" }
        }
    }
    return $null
}

New-Item -ItemType Directory -Force -Path $Downloads | Out-Null
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force -Path $Stage | Out-Null

# --- Spoolman version ---------------------------------------------------------
if ($SpoolmanVersion -eq "latest") {
    $headers = @{ "User-Agent" = "spoolman-windows-build" }
    if ($env:GITHUB_TOKEN) { $headers["Authorization"] = "Bearer $env:GITHUB_TOKEN" }
    $SpoolmanVersion = (Invoke-RestMethod -Uri "https://api.github.com/repos/Donkie/Spoolman/releases/latest" -Headers $headers).tag_name
}
$SpoolmanVersion = $SpoolmanVersion.TrimStart("v")
Write-Host "Building installer for Spoolman $SpoolmanVersion (Python $PythonVersion, WinSW $WinSWVersion)" -ForegroundColor Cyan

# --- Python -------------------------------------------------------------------
$pyZip = Get-Download "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" "python-$PythonVersion-embed-amd64.zip"
$pyDir = Join-Path $Stage "python"
Expand-Archive -Path $pyZip -DestinationPath $pyDir

# The embeddable Python ignores PYTHONPATH and only searches the folders listed in
# its ._pth file. Enable site-packages (for pip installs) and add Spoolman's folder.
$pth = Get-ChildItem $pyDir -Filter "python*._pth" | Select-Object -First 1
$pthLines = Get-Content $pth.FullName | ForEach-Object { if ($_ -match '^#\s*import site') { "import site" } else { $_ } }
$pthLines += "..\server"
Set-Content -Path $pth.FullName -Value $pthLines -Encoding Ascii

$python = Join-Path $pyDir "python.exe"
$getPip = Get-Download "https://bootstrap.pypa.io/get-pip.py" "get-pip.py"
Invoke-Checked $python $getPip --no-warn-script-location --disable-pip-version-check
# pip.exe & co. contain this build machine's path; the installer uses "python -m pip" instead.
Remove-Item -Recurse -Force (Join-Path $pyDir "Scripts") -ErrorAction SilentlyContinue

# --- Spoolman -----------------------------------------------------------------
$spoolmanZip = Get-Download "https://github.com/Donkie/Spoolman/releases/download/v$SpoolmanVersion/spoolman.zip" "spoolman-$SpoolmanVersion.zip"
$serverDir = Join-Path $Stage "server"
Expand-Archive -Path $spoolmanZip -DestinationPath $serverDir
foreach ($unneeded in @(".github", "tests", "tests_frontend", "tests_frontend_v2", "tests_integration", "Dockerfile",
        "entrypoint.sh", ".dockerignore", "lefthook.yml", ".gitattributes", ".gitignore", "uv.lock")) {
    Remove-Item -Recurse -Force (Join-Path $serverDir $unneeded) -ErrorAction SilentlyContinue
}
foreach ($required in @("spoolman\main.py", "requirements.txt", "alembic.ini", "migrations")) {
    if (-not (Test-Path (Join-Path $serverDir $required))) { throw "The Spoolman release is missing '$required'. Its layout may have changed." }
}

# --- Python packages (downloaded now, installed on the user's PC) -------------
$wheelsDir = Join-Path $Stage "wheels"
Invoke-Checked $python -m pip download --only-binary=:all: --dest $wheelsDir --requirement (Join-Path $serverDir "requirements.txt") --disable-pip-version-check

# --- Windows service wrapper --------------------------------------------------
$serviceDir = Join-Path $Stage "service"
New-Item -ItemType Directory -Force -Path $serviceDir | Out-Null
$winsw = Get-Download "https://github.com/winsw/winsw/releases/download/v$WinSWVersion/WinSW.NET461.exe" "WinSW-$WinSWVersion.NET461.exe"
Copy-Item $winsw (Join-Path $serviceDir "SpoolmanService.exe")
Copy-Item (Join-Path $RepoRoot "installer\service\*") $serviceDir

# --- Scripts, icon, notes -----------------------------------------------------
Copy-Item -Recurse (Join-Path $RepoRoot "installer\tools") (Join-Path $Stage "tools")
foreach ($file in "printer_simulator.py", "Test-Spoolman.bat", "bambu_simulator.py", "Test-Bambu.bat") {
    Copy-Item (Join-Path $RepoRoot "simulator\$file") (Join-Path $Stage "tools")
}
Copy-Item (Join-Path $serverDir "client\dist\favicon.ico") (Join-Path $Stage "spoolman.ico")
Copy-Item (Join-Path $RepoRoot "LICENSE") (Join-Path $Stage "LICENSE-installer.txt")
@"
Spoolman $SpoolmanVersion for Windows (installer revision $InstallerRevision)
Python $PythonVersion embeddable (includes SQLite)
WinSW $WinSWVersion
Built $(Get-Date -Format "yyyy-MM-dd HH:mm")
"@ | Set-Content -Path (Join-Path $Stage "VERSION.txt") -Encoding UTF8

Write-Host "Stage ready: $Stage" -ForegroundColor Green
if ($SkipInstaller) { return }

# --- Installer ----------------------------------------------------------------
$iscc = Find-InnoSetup
if (-not $iscc) {
    throw "Inno Setup (6 or 7) was not found. Install it from https://jrsoftware.org/isdl.php (or: winget install JRSoftware.InnoSetup), or run with -SkipInstaller."
}
Invoke-Checked $iscc "/DAppVersion=$SpoolmanVersion" "/DInstallerRevision=$InstallerRevision" "/DStageDir=$Stage" "/DOutputDir=$OutDir" (Join-Path $RepoRoot "installer\Spoolman.iss")
Write-Host "Installer ready: $(Join-Path $OutDir "SpoolmanSetup-$SpoolmanVersion.exe")" -ForegroundColor Green
