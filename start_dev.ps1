param(
  [switch]$Lan,
  [string]$Host = "",
  [string]$PublicBaseUrl = "",
  [string]$TailscaleUrl = "",
  [string]$ApiToken = "",
  [int]$BackendPort = 8000,
  [int]$FrontendPort = 5173
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force $LogDir | Out-Null

function Get-PrimaryIPv4 {
  $route = Get-NetIPConfiguration |
    Where-Object { $_.IPv4DefaultGateway -and $_.IPv4Address } |
    Select-Object -First 1
  if ($route) {
    return ($route.IPv4Address | Where-Object { $_.IPAddress -notlike "169.254.*" } | Select-Object -First 1).IPAddress
  }
  return ""
}

$ResolvedHost = if ($Host) { $Host } elseif ($Lan) { "0.0.0.0" } else { "127.0.0.1" }
$env:AURA_HOST = $ResolvedHost
$env:AURA_FRONTEND_HOST = $ResolvedHost
$env:AURA_BACKEND_PORT = "$BackendPort"
$env:AURA_FRONTEND_PORT = "$FrontendPort"
if ($PublicBaseUrl) { $env:AURA_PUBLIC_BASE_URL = $PublicBaseUrl.TrimEnd("/") }
if ($TailscaleUrl) { $env:AURA_TAILSCALE_URL = $TailscaleUrl.TrimEnd("/") }
if ($ApiToken) { $env:AURA_API_TOKEN = $ApiToken }

$LanIp = Get-PrimaryIPv4
$cors = @(
  "http://localhost:$FrontendPort",
  "http://127.0.0.1:$FrontendPort"
)
if ($LanIp) { $cors += "http://$LanIp`:$FrontendPort" }
if ($PublicBaseUrl) { $cors += $PublicBaseUrl.TrimEnd("/") }
if ($TailscaleUrl) { $cors += $TailscaleUrl.TrimEnd("/") }
$env:AURA_CORS_ORIGINS = ($cors | Select-Object -Unique) -join ","

$backendLog = Join-Path $LogDir "backend.out.log"
$backendErr = Join-Path $LogDir "backend.err.log"
$frontendLog = Join-Path $LogDir "frontend.out.log"
$frontendErr = Join-Path $LogDir "frontend.err.log"

Start-Process powershell -WindowStyle Hidden -ArgumentList @(
  "-NoProfile",
  "-ExecutionPolicy", "Bypass",
  "-File", "`"$Root\start_backend.ps1`""
) -RedirectStandardOutput $backendLog -RedirectStandardError $backendErr

Start-Sleep -Seconds 2

Start-Process powershell -WindowStyle Hidden -ArgumentList @(
  "-NoProfile",
  "-ExecutionPolicy", "Bypass",
  "-File", "`"$Root\start_frontend.ps1`""
) -RedirectStandardOutput $frontendLog -RedirectStandardError $frontendErr

Start-Sleep -Seconds 3

$LocalFrontend = "http://127.0.0.1:$FrontendPort"
$LanFrontend = if ($LanIp) { "http://$LanIp`:$FrontendPort" } else { "" }
$OpenUrl = if ($ResolvedHost -eq "0.0.0.0") { $LocalFrontend } else { "http://$ResolvedHost`:$FrontendPort" }
Start-Process $OpenUrl

Write-Host "AURA is starting."
Write-Host "Mode:      $(if ($ResolvedHost -eq '0.0.0.0') { 'LAN / phone' } else { 'local PC' })"
Write-Host "Frontend: $OpenUrl"
Write-Host "Backend:  http://$(if ($ResolvedHost -eq '0.0.0.0') { '127.0.0.1' } else { $ResolvedHost }):$BackendPort"
if ($LanFrontend) {
  Write-Host "Phone URL: $LanFrontend"
}
if ($PublicBaseUrl) {
  Write-Host "Public:    $PublicBaseUrl"
}
if ($TailscaleUrl) {
  Write-Host "Tailscale: $TailscaleUrl"
}
Write-Host "Logs:      $LogDir"
Write-Host ""
Write-Host "If Windows Firewall asks about Python or Node, allow access on Private networks for iPhone/LAN use."
