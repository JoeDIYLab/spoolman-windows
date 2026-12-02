<#
.SYNOPSIS
    Finishes a Spoolman installation. Run by the installer (as administrator) after the files are copied.

.DESCRIPTION
    1. Creates the data folders and the settings file in C:\ProgramData\Spoolman
    2. Installs Spoolman's Python packages into the bundled Python (offline, from the bundled wheels)
    3. Registers the "Spoolman" Windows service
    4. Opens the chosen port in Windows Firewall for devices on the local network
    5. Starts Spoolman and waits until it answers

    Everything is written to C:\ProgramData\Spoolman\logs\install.log.

    Exit codes: 0 = running, 1 = setup failed, 2 = installed but Spoolman did not answer in time.
#>
param(
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [int]$Port = 0
)

$ErrorActionPreference = "Stop"

$DataRoot   = Join-Path $env:ProgramData "Spoolman"
$LogDir     = Join-Path $DataRoot "logs"
$ConfigFile = Join-Path $DataRoot "spoolman.env"
$BambuConfigFile = Join-Path $DataRoot "bambu-printers.ini"
$LogFile   = Join-Path $LogDir "install.log"
$Python     = Join-Path $InstallDir "python\python.exe"
$ServiceExe = Join-Path $InstallDir "service\SpoolmanService.exe"

foreach ($dir in @($DataRoot, $LogDir, (Join-Path $DataRoot "data"), (Join-Path $DataRoot "backups"))) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}

function Write-Log([string]$Message) {
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Host $line
}

# Runs a program, copies its output into the log, and fails if it fails.
# $Arguments is one string: quote any paths in it yourself.
function Invoke-Logged([string]$FilePath, [string]$Arguments) {
    Write-Log "> `"$FilePath`" $Arguments"
    $out = [IO.Path]::GetTempFileName()
    $err = [IO.Path]::GetTempFileName()
    try {
        $p = Start-Process -FilePath $FilePath -ArgumentList $Arguments -NoNewWindow -Wait -PassThru `
            -RedirectStandardOutput $out -RedirectStandardError $err
        Get-Content $out, $err | Add-Content -Path $LogFile -Encoding UTF8
        if ($p.ExitCode -ne 0) { throw "`"$FilePath`" failed with exit code $($p.ExitCode)" }
    } finally {
        Remove-Item $out, $err -ErrorAction SilentlyContinue
    }
}

function Get-ConfiguredPort {
    $line = Get-Content $ConfigFile -ErrorAction SilentlyContinue | Where-Object { $_ -match '^\s*SPOOLMAN_PORT\s*=' } | Select-Object -Last 1
    if ($line -and ($line -split '=', 2)[1].Trim() -match '^\d+$') { return [int]$Matches[0] }
    return 7912
}

function Write-DefaultConfig([int]$NewPort) {
    $template = @"
# ---------------------------------------------------------------------------
#  Spoolman settings
# ---------------------------------------------------------------------------
#  Lines starting with # are comments and are ignored.
#  After changing anything here, restart Spoolman:
#    Start menu > Spoolman > Spoolman Manager > "Restart Spoolman"
#
#  All available settings are listed here:
#    https://github.com/Donkie/Spoolman/blob/master/.env.example
# ---------------------------------------------------------------------------

# The network port Spoolman listens on. Your printers and browsers use this
# number in the address, e.g. http://192.168.1.50:$NewPort
# If you change it, use "Repair Spoolman" in the Spoolman Manager afterwards
# so Windows Firewall lets the new port through.
SPOOLMAN_PORT=$NewPort

# Listen on all network adapters so printers on your network can connect.
# Set to 127.0.0.1 to only allow access from this PC.
SPOOLMAN_HOST=0.0.0.0

# Where the database, backups and logs are kept.
SPOOLMAN_DIR_DATA=$DataRoot\data
SPOOLMAN_DIR_BACKUPS=$DataRoot\backups
SPOOLMAN_DIR_LOGS=$DataRoot\logs

# Make a copy of the database every night (kept in the backups folder).
SPOOLMAN_AUTOMATIC_BACKUP=TRUE

# Logging detail: DEBUG, INFO, WARNING, ERROR
#SPOOLMAN_LOGGING_LEVEL=INFO

# Uncomment to use the previous (older) web interface instead of the new one.
#SPOOLMAN_LEGACY_CLIENT=TRUE

# Only needed if a web page on ANOTHER address (for example Fluidd or Mainsail
# opened from your printer) talks to Spoolman directly from your browser.
# Moonraker, OctoPrint and Home Assistant do NOT need this.
#SPOOLMAN_CORS_ORIGIN=http://192.168.1.60,http://mainsail.local
"@
    Set-Content -Path $ConfigFile -Value $template -Encoding UTF8
}

function Write-BambuConfig {
    $template = @"
; ---------------------------------------------------------------------------
;  Bambu Lab printers
; ---------------------------------------------------------------------------
;  Spoolman records the filament your Bambu Lab printers use (A1, A1 mini,
;  P1S, P1P, P2S, X1, H2D...). Add one section per printer, save this file,
;  then restart Spoolman (Spoolman Manager > "Restart Spoolman").
;
;  Lines starting with ; are comments. Remove the ; in front of the example
;  lines below and fill in your printer's details:
;
;    [name]       A short name for the printer, e.g. [P1S] or [H2D]. You use it
;                 in Spoolman: the spool in AMS slot A1 gets the location
;                 "P1S A1", the external spool "P1S Ext".
;    ip           The printer's IP address
;                 (printer screen: Settings > Network / WLAN).
;    serial       The printer's serial number
;                 (printer screen: Settings > Device, or in Bambu Studio).
;    access_code  The 8-character LAN access code
;                 (printer screen: Settings > Network / WLAN > Access Code).
;
;  Guide: https://github.com/JoeDIYLab/spoolman-windows/blob/main/docs/bambu-lab.md
; ---------------------------------------------------------------------------

;[P1S]
;ip = 192.168.1.60
;serial = 01P00A123456789
;access_code = 12345678

;[H2D]
;ip = 192.168.1.61
;serial = 0948AD123456789
;access_code = 87654321
"@
    Set-Content -Path $BambuConfigFile -Value $template -Encoding UTF8
    # Access codes are stored here, so only administrators (and the service) may read it.
    & icacls.exe $BambuConfigFile /inheritance:r /grant:r "*S-1-5-32-544:(F)" "*S-1-5-18:(F)" | Out-Null
}

function Set-ConfiguredPort([int]$NewPort) {
    $lines = @(Get-Content $ConfigFile)
    $found = $false
    $lines = $lines | ForEach-Object {
        if ($_ -match '^\s*SPOOLMAN_PORT\s*=') { $found = $true; "SPOOLMAN_PORT=$NewPort" } else { $_ }
    }
    if (-not $found) { $lines += "SPOOLMAN_PORT=$NewPort" }
    Set-Content -Path $ConfigFile -Value $lines -Encoding UTF8
}

function Test-SpoolmanHealthy([int]$CheckPort) {
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:$CheckPort/api/v1/health" -UseBasicParsing -TimeoutSec 5
        return $r.StatusCode -eq 200
    } catch {
        return $false
    }
}

try {
    Write-Log "=== Configuring Spoolman in $InstallDir ==="

    # 1. Settings file (kept as-is on upgrades, except for the port chosen in the installer)
    if (-not (Test-Path $ConfigFile)) {
        if ($Port -le 0) { $Port = 7912 }
        Write-DefaultConfig $Port
        Write-Log "Created settings file $ConfigFile"
    } elseif ($Port -gt 0 -and $Port -ne (Get-ConfiguredPort)) {
        Set-ConfiguredPort $Port
        Write-Log "Changed port in $ConfigFile to $Port"
    }
    $Port = Get-ConfiguredPort
    Write-Log "Spoolman will use port $Port"
    if (-not (Test-Path $BambuConfigFile)) {
        Write-BambuConfig
        Write-Log "Created Bambu Lab printer settings file $BambuConfigFile"
    }

    # 2. Python packages. Installed here rather than at build time because pip
    #    writes the install location into the small .exe helpers it creates.
    $wheels = Join-Path $InstallDir "wheels"
    $requirements = Join-Path $InstallDir "server\requirements.txt"
    Invoke-Logged $Python "-m pip install --no-index --find-links `"$wheels`" --requirement `"$requirements`" --no-warn-script-location --disable-pip-version-check"
    Invoke-Logged $Python "-c `"import sqlite3, aiosqlite, uvicorn, alembic, sqlalchemy; print('SQLite', sqlite3.sqlite_version, 'is ready')`""

    # 3. Windows service
    if (Get-Service -Name "Spoolman" -ErrorAction SilentlyContinue) {
        Write-Log "Removing the previous Spoolman service"
        try { Invoke-Logged $ServiceExe "stop" } catch { Write-Log $_.Exception.Message }
        try { Invoke-Logged $ServiceExe "uninstall" } catch { Write-Log $_.Exception.Message }
        Start-Sleep -Seconds 2
    }
    Invoke-Logged $ServiceExe "install"

    # 4. Firewall: allow devices on the same local network (printers, phones, other PCs)
    Get-NetFirewallRule -Group "Spoolman" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName "Spoolman (TCP $Port)" -Group "Spoolman" `
        -Description "Lets 3D printers and other devices on your local network reach Spoolman." `
        -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
        -Profile Any -RemoteAddress LocalSubnet | Out-Null
    Write-Log "Firewall rule added for TCP port $Port (local network only)"

    # 5. Start and wait for the first answer. The first start creates the database and can take a while.
    Invoke-Logged $ServiceExe "start"
    $deadline = (Get-Date).AddSeconds(120)
    while ((Get-Date) -lt $deadline) {
        if (Test-SpoolmanHealthy $Port) {
            Write-Log "Spoolman is running at http://localhost:$Port"
            exit 0
        }
        Start-Sleep -Seconds 2
    }
    Write-Log "WARNING: Spoolman was installed but did not answer within 2 minutes. See spoolman.log and SpoolmanService.err.log in $LogDir"
    exit 2
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    Write-Log $_.ScriptStackTrace
    exit 1
}
