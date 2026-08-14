@echo off
setlocal
rem Personal dev convenience: build the workspace, free the web port if a
rem stale process is still holding it, then boot the web profile. Not part
rem of any pnpm gate or CI check -- see tool/README.md.

set "PORT=3080"
set "REPO_ROOT=%~dp0.."
rem Keep the harness's runtime data (sessions, settings, credentials, ...)
rem inside the repo instead of %USERPROFILE%\.dsh -- see tool/README.md.
set "DSH_HOME=%REPO_ROOT%\.dshhome"

pushd "%REPO_ROOT%" || exit /b 1

echo [1/3] pnpm run build
call pnpm run build
if errorlevel 1 (
  echo build failed, aborting
  popd
  exit /b 1
)

echo [2/3] freeing port %PORT% if in use
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kill-port.ps1" -Port %PORT%

echo [3/3] pnpm dsh web
call pnpm dsh web

popd
endlocal
