[CmdletBinding()]
param(
    [string]$Distribution = 'Ubuntu-24.04',
    [string]$Repository = '/home/hp/Projects/mukyakazze'
)
$ErrorActionPreference = 'Stop'
& wsl.exe --distribution $Distribution --cd $Repository --exec bash scripts/local-dashboard.sh start
if ($LASTEXITCODE -ne 0) {
    throw "WSL dashboard startup failed (exit $LASTEXITCODE). Review the diagnostics above."
}
Start-Process 'http://localhost:8081'
