@echo off
setlocal
rem Personal dev convenience: push the current branch to origin with retries.
rem Pass --force-with-lease after a rebase. Not part of any pnpm gate or CI
rem check -- see tool/README.md.

set "PS_ARGS="
if /I "%~1"=="--force-with-lease" set "PS_ARGS=-ForceWithLease"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0push.ps1" %PS_ARGS%
exit /b %ERRORLEVEL%
