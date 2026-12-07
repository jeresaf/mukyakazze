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
$startup = @'
set -eu
if ! timeout -k 2s 8s docker info >/dev/null 2>&1; then
    if [ "$1" = start-docker ]; then
        timeout -k 2s 20s sudo -n systemctl start docker ||
            echo "Automatic Docker startup failed or requires an interactive sudo session." >&2
    fi
    if ! timeout -k 2s 8s docker info >/dev/null 2>&1; then
        echo "Docker is unavailable. Open this WSL distribution, run sudo systemctl start docker, and check docker info." >&2
        exit 1
    fi
fi
export MUK_DASHBOARD_PROJECT=mukyakazze-wsl MUK_DASHBOARD_PORT=8081
exec bash scripts/local-dashboard.sh start
'@
$startup = $startup.Replace("`r`n", "`n") + "`n"
# Pass the Bash program over stdin so Windows PowerShell does not rewrite
# embedded quotes in the native command line.
$startup | & wsl.exe --distribution $Distribution --cd $Repository --exec bash -s -- $mode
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
