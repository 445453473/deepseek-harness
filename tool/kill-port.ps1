<#
.SYNOPSIS
  Stop whatever process is listening on a local TCP port.
.DESCRIPTION
  Personal dev convenience for this workspace only: not part of any pnpm gate
  or CI check. Looks up the port's LISTENing owner via Get-NetTCPConnection
  and force-stops it. Safe to run when nothing is listening (no-op).
.PARAMETER Port
  TCP port to free. Defaults to 3080 (dsh web's default port).
#>
param(
  [int]$Port = 3080
)

$owners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
  Select-Object -ExpandProperty OwningProcess -Unique

if (-not $owners) {
  Write-Output "port $Port is already free"
  exit 0
}

foreach ($processId in $owners) {
  Stop-Process -Id $processId -Force
  Write-Output "killed PID $processId (was listening on port $Port)"
}
