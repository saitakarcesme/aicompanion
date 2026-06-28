$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"

function Invoke-Checked {
  param(
    [Parameter(Mandatory = $true)][string]$FilePath,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments
  )
  & $FilePath @Arguments
  if ($LASTEXITCODE -ne 0) {
    throw "$FilePath failed with exit code $LASTEXITCODE"
  }
}

if (!(Test-Path $VenvPython)) {
  Invoke-Checked "python" "-m" "venv" (Join-Path $Root ".venv")
}

Invoke-Checked $VenvPython "-m" "pip" "install" "--upgrade" "pip"
Invoke-Checked $VenvPython "-m" "pip" "install" "-r" (Join-Path $Root "backend\requirements.txt")
Invoke-Checked $VenvPython (Join-Path $Root "backend\scripts\setup_models.py")

Write-Host "Backend setup complete."
