@echo off
setlocal
rem Personal dev convenience: fetch the latest origin/master and rebase the
rem current branch onto it. Not part of any pnpm gate or CI check -- see
rem tool/README.md.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sync-master.ps1"
exit /b %ERRORLEVEL%
