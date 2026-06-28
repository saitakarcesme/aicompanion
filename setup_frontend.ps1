$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Push-Location (Join-Path $Root "frontend")
try {
  npm install
  if ($LASTEXITCODE -ne 0) {
    throw "npm install failed with exit code $LASTEXITCODE"
  }
} finally {
  Pop-Location
}
Write-Host "Frontend setup complete."
