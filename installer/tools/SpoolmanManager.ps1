<#
.SYNOPSIS
    Spoolman Manager: a simple menu for everyday Spoolman tasks on Windows.

.DESCRIPTION
    Run without arguments for the menu, or pass -Action to do one thing directly
    (the Start menu shortcuts do this):

      Open      Open Spoolman in the web browser
      Address   Show (and copy) the address printers should use
      Status    Show whether Spoolman is running
      Start / Stop / Restart
      Backup    Make a database backup right now
      Settings  Edit the settings file
      Logs      Open the logs folder
      Data      Open the data folder
      Repair    Re-run setup (packages, service, firewall)
#>
param(
    [ValidateSet("Menu", "Open", "Address", "Status", "Start", "Stop", "Restart", "Backup", "Settings", "Logs", "Data", "Repair")]
    [string]$Action = "Menu",
    [switch]$Pause
)

$InstallDir  = Split-Path $PSScriptRoot -Parent
$DataRoot    = Join-Path $env:ProgramData "Spoolman"
$ConfigFile  = Join-Path $DataRoot "spoolman.env"
$ServiceName = "Spoolman"

Add-Type -AssemblyName System.Windows.Forms

function Get-Port {
    $line = Get-Content $ConfigFile -ErrorAction SilentlyContinue | Where-Object { $_ -match '^\s*SPOOLMAN_PORT\s*=' } | Select-Object -Last 1
    if ($line -and ($line -split '=', 2)[1].Trim() -match '^\d+$') { return [int]$Matches[0] }
    return 7912
}

# IPv4 addresses of network adapters that are connected to a router, i.e. the ones printers can reach.
# Real Wi-Fi/Ethernet adapters come first so VPN and virtual adapters don't hide the right address.
function Get-LanAddresses {
    $ips = Get-NetIPConfiguration -ErrorAction SilentlyContinue |
        Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq "Up" } |
        Sort-Object @{ Expression = { [bool]$_.NetAdapter.HardwareInterface }; Descending = $true },
                    @{ Expression = { $_.NetIPv4Interface.InterfaceMetric } } |
        ForEach-Object { $_.IPv4Address.IPAddress }
    if (-not $ips) {
        $ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } |
            ForEach-Object { $_.IPAddress }
    }
    return @($ips | Select-Object -Unique)
}

function Get-SpoolmanInfo {
    try {
        return Invoke-RestMethod -Uri "http://127.0.0.1:$(Get-Port)/api/v1/info" -TimeoutSec 5
    } catch {
        return $null
    }
}

function Test-Admin {
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Re-runs this script as administrator for one action. Returns $true if we already are admin.
function Request-Admin([string]$ForAction) {
    if (Test-Admin) { return $true }
    try {
        Start-Process powershell.exe -Verb RunAs -Wait -ArgumentList `
            "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action $ForAction -Pause"
    } catch {
        Write-Host "Administrator permission is needed for this. Nothing was changed." -ForegroundColor Yellow
    }
    return $false
}

function Wait-ForSpoolman([int]$Seconds = 60) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (Get-SpoolmanInfo) { return $true }
        Start-Sleep -Seconds 2
    }
    return $false
}

function Show-Status {
    $service = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
    if (-not $service) {
        Write-Host "  Spoolman service is not installed. Choose 'Repair Spoolman'." -ForegroundColor Red
        return
    }
    $info = Get-SpoolmanInfo
    if ($info) {
        Write-Host ("  Status:  RUNNING  (Spoolman {0})" -f $info.version) -ForegroundColor Green
    } elseif ($service.Status -eq "Running") {
        Write-Host "  Status:  STARTING (or not responding yet)" -ForegroundColor Yellow
    } else {
        Write-Host "  Status:  STOPPED" -ForegroundColor Red
    }
    $port = Get-Port
    Write-Host "  On this PC:      http://localhost:$port"
    foreach ($ip in Get-LanAddresses) { Write-Host "  On your network: http://${ip}:$port" }
}

function Show-Address {
    $port = Get-Port
    $ips = Get-LanAddresses
    $main = if ($ips.Count -gt 0) { "http://$($ips[0]):$port" } else { "http://$($env:COMPUTERNAME.ToLower()).local:$port" }

    $lines = @()
    if (-not (Get-SpoolmanInfo)) {
        $lines += "NOTE: Spoolman is not answering right now. Start it from the Spoolman Manager."
        $lines += ""
    }
    $lines += "Use this address on your 3D printers, phone or other computers:"
    $lines += ""
    $lines += "    $main"
    foreach ($ip in $ips | Select-Object -Skip 1) { $lines += "    http://${ip}:$port   (other network adapter)" }
    $lines += "    http://$($env:COMPUTERNAME.ToLower()).local:$port   (by computer name, works on most networks)"
    $lines += ""
    $lines += "Klipper (Mainsail / Fluidd): add this to moonraker.conf"
    $lines += ""
    $lines += "    [spoolman]"
    $lines += "    server: $main"
    $lines += "    sync_rate: 5"
    $lines += ""
    $lines += "OctoPrint: install the 'Spoolman' plugin and enter the address above."
    $lines += ""
    $lines += "Tip: give this PC a fixed IP address in your router (a 'DHCP reservation')"
    $lines += "so the address never changes."
    $lines += ""
    $lines += "(This text has been copied to your clipboard.)"

    $text = $lines -join "`r`n"
    Set-Clipboard -Value $text
    [System.Windows.Forms.MessageBox]::Show($text, "Spoolman address", "OK", "Information") | Out-Null
}

function Invoke-ServiceCommand([string]$Command) {
    if (-not (Request-Admin $Command)) { return }
    $exe = Join-Path $InstallDir "service\SpoolmanService.exe"
    Write-Host "  $Command Spoolman..."
    & $exe $Command.ToLower() | Out-Null
    if ($Command -ne "Stop") {
        if (Wait-ForSpoolman 90) { Write-Host "  Spoolman is running." -ForegroundColor Green }
        else { Write-Host "  Spoolman did not answer yet. Check the logs folder if this keeps happening." -ForegroundColor Yellow }
    } else {
        Write-Host "  Spoolman is stopped. It will start again automatically when Windows restarts." -ForegroundColor Yellow
    }
}

function Invoke-Backup {
    try {
        Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$(Get-Port)/api/v1/backup" -TimeoutSec 60 | Out-Null
        Write-Host "  Backup created in $DataRoot\backups" -ForegroundColor Green
        Start-Process explorer.exe (Join-Path $DataRoot "backups")
    } catch {
        Write-Host "  Backup failed - is Spoolman running? ($($_.Exception.Message))" -ForegroundColor Red
    }
}

function Edit-Settings {
    if (-not (Test-Admin)) {
        Write-Host "  Opening the settings file in Notepad (Windows will ask for permission)..."
        try { Start-Process notepad.exe -ArgumentList "`"$ConfigFile`"" -Verb RunAs -Wait } catch { return }
    } else {
        Start-Process notepad.exe -ArgumentList "`"$ConfigFile`"" -Wait
    }
    $answer = [System.Windows.Forms.MessageBox]::Show(
        "Restart Spoolman now so your changes take effect?`r`n`r`nIf you changed the port, choose 'Repair Spoolman' instead so the firewall is updated too.",
        "Spoolman settings", "YesNo", "Question")
    if ($answer -eq "Yes") { Invoke-ServiceCommand "Restart" }
}

function Invoke-Repair {
    if (-not (Request-Admin "Repair")) { return }
    Write-Host "  Re-running Spoolman setup. This can take a minute..."
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "Configure.ps1") -InstallDir $InstallDir
    switch ($LASTEXITCODE) {
        0 { Write-Host "  Repair finished. Spoolman is running." -ForegroundColor Green }
        2 { Write-Host "  Repair finished, but Spoolman is not answering yet. See $DataRoot\logs" -ForegroundColor Yellow }
        default { Write-Host "  Repair failed. Details: $DataRoot\logs\install.log" -ForegroundColor Red }
    }
}

function Invoke-Action([string]$Name) {
    switch ($Name) {
        "Open"     { Start-Process "http://localhost:$(Get-Port)" }
        "Address"  { Show-Address }
        "Status"   { Show-Status }
        "Start"    { Invoke-ServiceCommand "Start" }
        "Stop"     { Invoke-ServiceCommand "Stop" }
        "Restart"  { Invoke-ServiceCommand "Restart" }
        "Backup"   { Invoke-Backup }
        "Settings" { Edit-Settings }
        "Logs"     { Start-Process explorer.exe (Join-Path $DataRoot "logs") }
        "Data"     { Start-Process explorer.exe $DataRoot }
        "Repair"   { Invoke-Repair }
    }
}

if ($Action -ne "Menu") {
    Invoke-Action $Action
    if ($Pause) { Read-Host "`n  Press Enter to close" | Out-Null }
    exit 0
}

$menu = [ordered]@{
    "1" = @("Open", "Open Spoolman in my web browser")
    "2" = @("Address", "Show the address for my 3D printers")
    "3" = @("Restart", "Restart Spoolman")
    "4" = @("Stop", "Stop Spoolman")
    "5" = @("Start", "Start Spoolman")
    "6" = @("Backup", "Back up the database now")
    "7" = @("Settings", "Edit settings")
    "8" = @("Logs", "Open the logs folder")
    "9" = @("Data", "Open the data folder (database and backups)")
    "R" = @("Repair", "Repair Spoolman (re-run setup)")
}

$Host.UI.RawUI.WindowTitle = "Spoolman Manager"
while ($true) {
    Clear-Host
    Write-Host ""
    Write-Host "  SPOOLMAN MANAGER" -ForegroundColor Cyan
    Write-Host "  ================" -ForegroundColor Cyan
    Show-Status
    Write-Host ""
    foreach ($key in $menu.Keys) { Write-Host ("   {0}  {1}" -f $key, $menu[$key][1]) }
    Write-Host "   Q  Quit"
    Write-Host ""
    $choice = (Read-Host "  Choose an option").Trim().ToUpper()
    if ($choice -eq "Q") { break }
    if ($menu.Contains($choice)) {
        Write-Host ""
        Invoke-Action $menu[$choice][0]
        if ($menu[$choice][0] -notin @("Open", "Address", "Logs", "Data")) {
            Read-Host "`n  Press Enter to go back to the menu" | Out-Null
        }
    }
}
