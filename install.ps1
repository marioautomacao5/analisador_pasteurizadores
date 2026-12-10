param([Parameter(Mandatory=$true)][string]$Project)
$ErrorActionPreference='Stop'
$Project=(Resolve-Path $Project).Path
if (!(Test-Path "$Project\sources.json")) { throw 'Projeto inválido' }
$backup=Join-Path $Project ('backup_schema_'+(Get-Date -Format yyyyMMdd_HHmmss))
$files=@('central_service/schema_admin.py','central_service/workers/acquisition.py','central_service/main.py','central_service/sources/sqlserver_reader.py','central_service/analytics_store.py','ui/pages/acquisition_management.py','dashboard.py','ui/layout.py')
foreach($f in $files){
 $dst=Join-Path $Project $f; $bak=Join-Path $backup $f
 if(Test-Path $dst){ New-Item -ItemType Directory -Force (Split-Path $bak)|Out-Null; Copy-Item $dst $bak }
 Copy-Item (Join-Path $PSScriptRoot $f) $dst -Force
}
Copy-Item "$Project\sources.json" $backup
Write-Host "Backup: $backup. Nenhum DDL executado."
