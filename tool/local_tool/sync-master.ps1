#Requires -Version 5.1
# Fetch the latest origin/master and rebase the current branch onto it.
# Personal local convenience; not part of any pnpm gate or CI check.
# See tool/README.md.

$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $RepoRoot

function Invoke-Git {
  param(
    [Parameter(Mandatory = $true)]
    [string[]]$GitArgs
  )
  & git -c http.version=HTTP/1.1 @GitArgs
  if ($LASTEXITCODE -ne 0) {
    throw "git $($GitArgs -join ' ') failed with exit $LASTEXITCODE"
  }
}

function Invoke-GitFetchMaster {
  $attempts = 3
  for ($attempt = 1; $attempt -le $attempts; $attempt++) {
    Write-Host "[fetch] origin/master attempt $attempt/$attempts"
    & git -c http.version=HTTP/1.1 fetch --no-tags origin '+refs/heads/master:refs/remotes/origin/master'
    if ($LASTEXITCODE -eq 0) {
      return
    }
    if ($attempt -lt $attempts) {
      Start-Sleep -Seconds (2 * $attempt)
    }
  }
  throw 'fetch origin/master failed after 3 attempts'
}

$dirty = git status --porcelain
if ($dirty) {
  throw 'working tree is dirty; commit or stash before syncing master'
}

$branch = (git rev-parse --abbrev-ref HEAD).Trim()
if ($branch -eq 'HEAD') {
  throw 'detached HEAD; switch to a branch before syncing master'
}

$oldMaster = (git rev-parse origin/master).Trim()
Invoke-GitFetchMaster
$newMaster = (git rev-parse origin/master).Trim()
Write-Host "[master] $oldMaster -> $newMaster"

if ($branch -eq 'master') {
  Invoke-Git -GitArgs @('merge', '--ff-only', 'origin/master')
  Write-Host '[done] master is up to date with origin/master'
  exit 0
}

& git merge-base HEAD origin/master 1>$null 2>$null
$hasMergeBase = ($LASTEXITCODE -eq 0)

if ($hasMergeBase) {
  & git rebase origin/master
} else {
  Write-Host "[rebase] shallow history has no merge-base; rebasing onto origin/master from $oldMaster"
  & git rebase --onto origin/master $oldMaster
}

if ($LASTEXITCODE -ne 0) {
  Write-Host '[stop] rebase paused on conflicts; resolve files, then run: git add <files>; git rebase --continue'
  Write-Host '[stop] or abort with: git rebase --abort'
  exit 1
}

Write-Host "[done] $branch rebased onto origin/master $newMaster"
