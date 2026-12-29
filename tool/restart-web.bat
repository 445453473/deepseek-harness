@echo off
setlocal
rem Personal dev convenience: skip the build step and just free the web port
rem if a stale process is still holding it, then boot the web profile. Use
rem this when lib/ is already up to date and you only need a quick restart;
rem use dev-web.bat instead after changing source. Not part of any pnpm gate
rem or CI check -- see tool/README.md.

set "PORT=3080"
set "REPO_ROOT=%~dp0.."
rem Keep the harness's runtime data (sessions, settings, credentials, ...)
rem inside the repo instead of %USERPROFILE%\.dsh -- see tool/README.md.
set "DSH_HOME=%REPO_ROOT%\.dshhome"

pushd "%REPO_ROOT%" || exit /b 1

echo [1/2] freeing port %PORT% if in use
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kill-port.ps1" -Port %PORT%

echo [2/2] pnpm dsh web
call pnpm dsh web

popd
endlocal
