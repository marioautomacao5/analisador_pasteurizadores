$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (!(Test-Path ".env.central")) { Copy-Item ".env.central.example" ".env.central" }
python -m pip install -r requirements-central.txt
if ($LASTEXITCODE -ne 0) { throw "Falha na instalação" }
