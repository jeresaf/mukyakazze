[CmdletBinding()]
param(
    [ValidateSet('Status','Health','Initialize','Start','Stop','Backup')] [string]$Action = 'Status',
    [switch]$Retained,
    [ValidateRange(1024,65535)] [int]$Port = 8081,
    [string]$AgeRecipient,
    [string]$Destination
)
$ErrorActionPreference = 'Stop'
$source = Split-Path -Parent $PSScriptRoot
$project = if ($Retained) { 'mukyakazze' } else { 'mukyakazze-07b-local' }
if ($Retained) { $Port = 8080 }
$private = Join-Path $source '.local'
$envFile = Join-Path $private 'dashboard.env'
$services = @('db', 'backend', 'admin')

function Invoke-Docker([string[]]$Arguments) {
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Docker operation failed with exit code $LASTEXITCODE." }
}

function Find-Service([string]$Service) {
    $ids = @(Invoke-Docker @('ps', '-a', '--filter', "label=com.docker.compose.project=$project",
            '--filter', "label=com.docker.compose.service=$Service", '--format', '{{.ID}}'))
    if ($ids.Count -ne 1 -or $ids[0] -notmatch '^[a-f0-9]{12,64}$') {
        throw "Expected one retained container for service $Service."
    }
    return $ids[0]
}

function Confirm-Health {
    $response = Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:$Port/health/ready/" -TimeoutSec 5
    if ($response.StatusCode -ne 200 -or ($response.Content | ConvertFrom-Json).status -ne 'ready') {
        throw 'Dashboard readiness check failed.'
    }
    Write-Output "Dashboard ready at http://localhost:$Port"
}

function New-Secret {
    $bytes = New-Object byte[] 48
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return [Convert]::ToBase64String($bytes)
}

switch ($Action) {
    'Status' {
        Invoke-Docker @('ps', '-a', '--filter', "label=com.docker.compose.project=$project",
            '--format', 'table {{.Names}}\t{{.Status}}\t{{.Ports}}')
        return
    }
    'Health' { Confirm-Health; return }
    'Initialize' {
        if ($Retained) { throw 'Initialization is available only for the disposable project.' }
        New-Item -Path $private -ItemType Directory -Force | Out-Null
        $stream = [IO.File]::Open($envFile, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try {
            $text = @(
                'DJANGO_DEBUG=1', 'DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,backend',
                'POSTGRES_DB=muk_dashboard_fixture', 'POSTGRES_USER=muk_dashboard_fixture',
                "DJANGO_SECRET_KEY=$(New-Secret)", "POSTGRES_PASSWORD=$(New-Secret)"
            ) -join "`n"
            $bytes = [Text.Encoding]::UTF8.GetBytes($text + "`n")
            $stream.Write($bytes, 0, $bytes.Length)
        } finally { $stream.Dispose() }
        Write-Output 'Created ignored disposable dashboard configuration.'
        return
    }
    'Backup' {
        if (-not $Retained -or -not $AgeRecipient -or -not $Destination) {
            throw 'Backup requires the retained project, a public age recipient and a new private output path.'
        }
        & python (Join-Path $PSScriptRoot 'local-dashboard-backup.py') (Find-Service 'db') $AgeRecipient $Destination
        if ($LASTEXITCODE -ne 0) { throw 'Encrypted dashboard backup failed.' }
        return
    }
}
if ($Retained) {
    # Start or stop exactly the existing containers. Compose cannot recreate them.
    $ids = @($services | ForEach-Object { Find-Service $_ })
    if ($Action -eq 'Start') {
        Invoke-Docker @('start', $ids[0]) | Out-Null
        $ready = $false
        for ($attempt = 0; $attempt -lt 25; $attempt++) {
            $state = & docker inspect --format '{{json .State.Health}}' $ids[0] | ConvertFrom-Json
            if ($LASTEXITCODE -eq 0 -and $state.Status -eq 'healthy') { $ready = $true; break }
            Start-Sleep -Seconds 2
        }
        if (-not $ready) { throw 'The retained database did not become healthy.' }
        Invoke-Docker @('start', $ids[1], $ids[2]) | Out-Null
    } else {
        Invoke-Docker @('stop', $ids[2], $ids[1], $ids[0]) | Out-Null
    }
} else {
    if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) { throw 'Run Initialize for the disposable project.' }
    if ($Port -eq 8080) { throw 'Port 8080 is reserved for the retained dashboard.' }
    $oldFile, $oldPort = $env:MUK_LOCAL_ENV_FILE, $env:MUK_LOCAL_PORT
    try {
        $env:MUK_LOCAL_ENV_FILE = $envFile
        $env:MUK_LOCAL_PORT = [string]$Port
        $compose = @('compose','--project-directory',$source,'--env-file',$envFile,'-p',$project,'-f',(Join-Path $source 'compose.yaml'))
        if ($Action -eq 'Start') { Invoke-Docker ($compose + @('up','--build','--wait','-d')) }
        else { Invoke-Docker ($compose + @('stop')) }
    } finally {
        $env:MUK_LOCAL_ENV_FILE = $oldFile
        $env:MUK_LOCAL_PORT = $oldPort
    }
}
