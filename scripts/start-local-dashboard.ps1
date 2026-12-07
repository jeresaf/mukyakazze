[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9_. -]+$')] [string]$Distribution = 'Ubuntu-24.04',
    [ValidatePattern('^/[A-Za-z0-9_./ -]+$')] [string]$Repository = '/home/hp/Projects/mukyakazze',
    [switch]$StartDocker,
    [switch]$InstallDesktopShortcut
)
$ErrorActionPreference = 'Stop'

if ($InstallDesktopShortcut) {
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $linkPath = Join-Path $desktop 'MUKYAKAZZE Dashboard.lnk'
    if (Test-Path -LiteralPath $linkPath) {
        throw "Shortcut already exists at $linkPath. Move it before installing a new one."
    }
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($linkPath)
    $shortcut.TargetPath = (Get-Process -Id $PID).Path
    $shortcut.Arguments = "-NoProfile -File `"$PSCommandPath`" -Distribution `"$Distribution`" -Repository `"$Repository`""
    if ($StartDocker) { $shortcut.Arguments += ' -StartDocker' }
    $shortcut.WorkingDirectory = $PSScriptRoot
    $shortcut.Save()
    Write-Output "Created $linkPath"
    return
}

$mode = if ($StartDocker) { 'start-docker' } else { 'check-docker' }
& wsl.exe --distribution $Distribution --cd $Repository --exec bash scripts/local-dashboard-wsl-launch.sh $mode
if ($LASTEXITCODE -ne 0) {
    throw "WSL dashboard startup failed (exit $LASTEXITCODE). Review the diagnostics above."
}
try {
    $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:8081/health/ready/' -TimeoutSec 5
    if ($response.StatusCode -ne 200 -or ($response.Content | ConvertFrom-Json).status -ne 'ready') {
        throw 'Unexpected readiness response.'
    }
} catch {
    throw "WSL reports ready but Windows localhost:8081 failed readiness. Check WSL localhost forwarding. $($_.Exception.Message)"
}
Start-Process 'http://localhost:8081'
