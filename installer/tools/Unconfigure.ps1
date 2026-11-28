<#
.SYNOPSIS
    Removes the Spoolman Windows service and firewall rule. Run by the uninstaller.
    Your database in C:\ProgramData\Spoolman is NOT touched here; the uninstaller asks about it separately.
#>
param(
    [Parameter(Mandatory = $true)][string]$InstallDir
)

$ServiceExe = Join-Path $InstallDir "service\SpoolmanService.exe"

if (Get-Service -Name "Spoolman" -ErrorAction SilentlyContinue) {
    if (Test-Path $ServiceExe) {
        & $ServiceExe stop | Out-Null
        & $ServiceExe uninstall | Out-Null
    } else {
        Stop-Service -Name "Spoolman" -Force -ErrorAction SilentlyContinue
        & sc.exe delete Spoolman | Out-Null
    }
}

# Make sure no Spoolman Python process keeps files locked.
$pythonDir = Join-Path $InstallDir "python"
Get-Process -Name python, pythonw -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith($pythonDir, [StringComparison]::OrdinalIgnoreCase) } |
    Stop-Process -Force -ErrorAction SilentlyContinue

# Firewall: the rule the installer made, rules added by hand that are named "Spoolman...", and
# rules Windows created for Spoolman's python.exe (e.g. after an "allow access" prompt).
Get-NetFirewallRule -Group "Spoolman" -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
Get-NetFirewallRule -DisplayName "Spoolman*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
# Trailing backslash so "C:\Program Files\Spoolman" doesn't also match "C:\Program Files\Spoolman2".
$installPrefix = $InstallDir.TrimEnd('\') + '\'
Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue |
    Where-Object { $_.Program -and [Environment]::ExpandEnvironmentVariables($_.Program).StartsWith($installPrefix, [StringComparison]::OrdinalIgnoreCase) } |
    Get-NetFirewallRule -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue

exit 0
