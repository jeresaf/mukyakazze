@echo off
setlocal
rem Windows desktop launcher for the retained Ubuntu WSL dashboard.
wsl.exe --distribution Ubuntu-24.04 --cd /home/hp/Projects/mukyakazze --exec bash scripts/local-dashboard-wsl-launch.sh start-docker
if errorlevel 1 goto failed

rem Query Windows localhost separately before opening a browser window.
powershell.exe -NoProfile -NonInteractive -Command "try { $r=Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:8081/health/ready/' -TimeoutSec 5; if ($r.StatusCode -ne 200 -or ($r.Content | ConvertFrom-Json).status -ne 'ready') { throw 'Unexpected readiness response' } } catch { Write-Error $_; exit 1 }"
if errorlevel 1 (
    echo WSL reports ready but Windows localhost:8081 failed readiness. Check WSL localhost forwarding.
    goto failed
)
start "" "http://localhost:8081"
exit /b 0

:failed
echo Dashboard startup failed. Review the messages above.
pause
exit /b 1
