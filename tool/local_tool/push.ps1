#Requires -Version 5.1
# Push the current branch to origin with retries. Personal local convenience;
# not part of any pnpm gate or CI check. See tool/README.md.
# After a rebase, pass -ForceWithLease.

param(
  [switch]$ForceWithLease
)

$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $RepoRoot

$branch = (git rev-parse --abbrev-ref HEAD).Trim()
if ($branch -eq 'HEAD') {
  throw 'detached HEAD; switch to a branch before pushing'
}

$pushArgs = @('-c', 'http.version=HTTP/1.1', 'push', '--no-tags', '-u', 'origin', "HEAD:refs/heads/$branch")
if ($ForceWithLease) {
  $pushArgs = @('-c', 'http.version=HTTP/1.1', 'push', '--no-tags', '--force-with-lease', '-u', 'origin', "HEAD:refs/heads/$branch")
}

$attempts = 3
for ($attempt = 1; $attempt -le $attempts; $attempt++) {
  Write-Host "[push] $branch attempt $attempt/$attempts"
  & git @pushArgs
  if ($LASTEXITCODE -eq 0) {
    Write-Host "[done] pushed $branch to origin"
    exit 0
  }
  if ($attempt -lt $attempts) {
    Start-Sleep -Seconds (2 * $attempt)
  }
}

throw "push $branch failed after 3 attempts"
