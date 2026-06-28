$ErrorActionPreference = "Stop"

$BackendPort = if ($env:AURA_BACKEND_PORT) { $env:AURA_BACKEND_PORT } else { "8000" }
$FrontendPort = if ($env:AURA_FRONTEND_PORT) { $env:AURA_FRONTEND_PORT } else { "5173" }

$configs = Get-NetIPConfiguration | Where-Object { $_.IPv4Address }
$addresses = foreach ($config in $configs) {
  foreach ($address in $config.IPv4Address) {
    if ($address.IPAddress -notlike "169.254.*" -and $address.IPAddress -ne "127.0.0.1") {
      [PSCustomObject]@{
        Interface = $config.InterfaceAlias
        IPv4 = $address.IPAddress
        Frontend = "http://$($address.IPAddress):$FrontendPort"
        Backend = "http://$($address.IPAddress):$BackendPort"
      }
    }
  }
}

if (!$addresses) {
  Write-Host "No private LAN IPv4 address detected."
  exit 0
}

$addresses | Format-Table -AutoSize
Write-Host ""
Write-Host "For iPhone LAN mode run:"
Write-Host "  .\Start-Aura.ps1 -Lan"
Write-Host ""
Write-Host "If Windows Firewall prompts for Python or Node, allow Private network access."
Write-Host "This script only prints instructions; it does not change firewall settings."
