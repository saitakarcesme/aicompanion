$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$HostName = if ($env:AURA_FRONTEND_HOST) { $env:AURA_FRONTEND_HOST } else { "127.0.0.1" }
$Port = if ($env:AURA_FRONTEND_PORT) { $env:AURA_FRONTEND_PORT } else { "5173" }
Push-Location (Join-Path $Root "frontend")
try {
  npm run dev -- --host $HostName --port $Port
} finally {
  Pop-Location
}
