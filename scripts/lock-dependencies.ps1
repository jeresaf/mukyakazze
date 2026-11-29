# Resolve locks in fresh Linux containers, without using a local node_modules or database.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontend = Join-Path $root 'apps/admin-web/package.json'
$backend = Join-Path $root 'backend/requirements.txt'
if (!(Test-Path $frontend) -or !(Test-Path $backend)) { throw 'Project dependency manifests not found.' }

Write-Host 'Resolving Node 22 dependency lock in a clean container...'
$nodeLock = & docker run --rm --mount "type=bind,source=$frontend,target=/input/package.json,readonly" node:22-alpine sh -ec 'mkdir /tmp/resolve; cp /input/package.json /tmp/resolve/; cd /tmp/resolve; npm install --package-lock-only --ignore-scripts --no-audit --no-fund >&2; cat package-lock.json'
if ($LASTEXITCODE -ne 0 -or !$nodeLock) { throw 'Node lock resolution failed; no lock files were written.' }
$nodeText = ($nodeLock -join "`n") + "`n"
if ($nodeText.TrimStart()[0] -ne '{' -or $nodeText.TrimEnd()[-1] -ne '}' -or $nodeText -notmatch '"lockfileVersion"\s*:\s*3') { throw 'Unexpected Node lock output; no lock files were written.' }

Write-Host 'Resolving Python 3.13 dependency lock in a clean container...'
$pythonLock = & docker run --rm --mount "type=bind,source=$backend,target=/input/requirements.txt,readonly" python:3.13-slim sh -ec 'python -m pip install --disable-pip-version-check --no-cache-dir -r /input/requirements.txt >&2; python -m pip check >&2; python -m pip freeze'
if ($LASTEXITCODE -ne 0 -or !$pythonLock) { throw 'Python lock resolution failed; no lock files were written.' }
foreach ($line in $pythonLock) {
    if ($line -notmatch '^[A-Za-z0-9_.-]+==[^\s]+$') { throw 'Unexpected Python lock output; no lock files were written.' }
}
$pythonText = ($pythonLock -join "`n") + "`n"
foreach ($pin in @('Django==5.2.17','djangorestframework==3.18.2','Pillow==13.0.0','pytest==9.0.3','psycopg==3.2.12','psycopg-binary==3.2.12','openpyxl==3.1.5','pytest-django==4.11.1','defusedxml==0.7.1')) {
    if ($pythonLock -notcontains $pin) { throw "Expected Python dependency missing: $pin" }
}

$nodePath = Join-Path $root 'apps/admin-web/package-lock.json'
$pythonPath = Join-Path $root 'backend/requirements.lock.txt'
$utf8 = New-Object System.Text.UTF8Encoding($false)
if (Test-Path $nodePath) {
    $backup = Join-Path ([System.IO.Path]::GetTempPath()) ("mukyakazze-package-lock-" + [guid]::NewGuid().ToString('N') + '.json')
    Copy-Item -LiteralPath $nodePath -Destination $backup
    Write-Host "Previous npm lock backed up outside the repository: $backup"
}
[System.IO.File]::WriteAllText($nodePath, $nodeText, $utf8)
[System.IO.File]::WriteAllText($pythonPath, $pythonText, $utf8)
Write-Host 'Both dependency locks generated. Commit them with the dependency manifests and CI changes.'
