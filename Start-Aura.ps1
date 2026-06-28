param(
  [switch]$Lan,
  [string]$Host = "",
  [string]$PublicBaseUrl = "",
  [string]$TailscaleUrl = "",
  [string]$ApiToken = "",
  [int]$BackendPort = 8000,
  [int]$FrontendPort = 5173
)

& "$PSScriptRoot\start_dev.ps1" @PSBoundParameters
