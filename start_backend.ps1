$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (!(Test-Path $Python)) {
  $Python = "python"
}
$HostName = if ($env:AURA_HOST) { $env:AURA_HOST } else { "127.0.0.1" }
$Port = if ($env:AURA_BACKEND_PORT) { $env:AURA_BACKEND_PORT } else { "8000" }
$env:PYTHONPATH = $Root
& $Python -m uvicorn backend.app.main:app --host $HostName --port $Port --reload
