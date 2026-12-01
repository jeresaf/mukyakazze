[CmdletBinding()]
param(
    [ValidateSet('ExistingBrowser', 'Docker')] [string]$Mode = 'Docker',
    [string]$DockerStoragePath,
    [ValidateRange(0.25, 1024)] [double]$MinimumFreeGiB
)

$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$paths = @($workspace)
if ($Mode -eq 'Docker') {
    if (!$DockerStoragePath) {
        $DockerStoragePath = Join-Path $env:LOCALAPPDATA 'Docker\wsl'
    }
    if (!(Test-Path -LiteralPath $DockerStoragePath)) {
        throw 'Supply the Docker Desktop disk image path with -DockerStoragePath.'
    }
    $paths += (Resolve-Path -LiteralPath $DockerStoragePath).ProviderPath
}

if (!$PSBoundParameters.ContainsKey('MinimumFreeGiB')) {
    $MinimumFreeGiB = if ($Mode -eq 'Docker') { 8 } else { 0.25 }
}

$volumes = @($paths | ForEach-Object { [IO.Path]::GetPathRoot($_) } | Select-Object -Unique |
    ForEach-Object {
        $drive = [IO.DriveInfo]::new($_)
        [pscustomobject]@{
            volume = $drive.Name
            available_bytes = $drive.AvailableFreeSpace
            sufficient = $drive.AvailableFreeSpace -ge ($MinimumFreeGiB * 1GB)
        }
    })
$sufficient = @($volumes | Where-Object { !$_.sufficient }).Count -eq 0
[pscustomobject]@{
    mode = $Mode
    minimum_free_gib = $MinimumFreeGiB
    volumes = $volumes
    passed = $sufficient
} | ConvertTo-Json -Depth 4

if (!$sufficient) {
    throw 'Insufficient disk space for the selected qualification. Use the isolated hosted Linux workflow.'
}
