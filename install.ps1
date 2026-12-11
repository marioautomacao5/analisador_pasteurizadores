$ErrorActionPreference = "Stop"
$root = (Get-Location).Path
$package = $PSScriptRoot
if ($root -eq $package) { throw "Execute na raiz do projeto, com pacote em pasta separada" }
$files = @(
    "central_service/main.py"
    "services/catalog.py"
    "ui/pages/acquisition_management.py"
    "central_service/historical.py"
)
if ((Get-FileHash -Algorithm SHA256 (Join-Path $root "central_service/main.py")).Hash -ne "40E0653AE8F0D50227CF4F481E6D304FE84C7CEBAC8F58571078D1A1FB282495") { throw "Versao divergente: central_service/main.py" }
if ((Get-FileHash -Algorithm SHA256 (Join-Path $root "services/catalog.py")).Hash -ne "528921E39275587E70A6757D73AE645854794442ABD8821DBAF6C3C62D47395E") { throw "Versao divergente: services/catalog.py" }
if ((Get-FileHash -Algorithm SHA256 (Join-Path $root "ui/pages/acquisition_management.py")).Hash -ne "A257C358DED14C2A7A3502CC3AF2F1285C9C7FE75D051B195FE2EE3D7138DEC8") { throw "Versao divergente: ui/pages/acquisition_management.py" }
if (Test-Path (Join-Path $root "central_service/historical.py")) { throw "Arquivo ja existe: central_service/historical.py" }
$backup = Join-Path $root ("backups/backfill_" + (Get-Date -Format yyyyMMdd_HHmmss))
foreach ($f in $files) {
$dest = Join-Path $root $f
if (Test-Path $dest) { $b = Join-Path $backup $f; New-Item -ItemType Directory -Force (Split-Path $b) | Out-Null; Copy-Item $dest $b }
Copy-Item (Join-Path $package $f) $dest
}
Write-Host "Instalado. Backup: $backup"