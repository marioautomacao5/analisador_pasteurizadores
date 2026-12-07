# Industrial Analytics — Manual de instalação e migração
**Revisão 1.0 | 07/12/2026 | Storage V1.1 candidato | Piloto supervisionado**

## 1. Escopo e pré-requisitos
Migração dos quatro pasteurizadores PET, SIG01, SIG02 e SIG03 sem reiniciar o histórico. Base: ZIP industrial_analytics_base_v1_1.zip, sobreposto pelo storage_v1_1_candidato.zip, e testes operacionais de 07/12/2026. Não é uma homologação de produção crítica. Responsáveis: Automação (aplicação e CDC), TI (host, rede, contas e backup), Qualidade (validação dos estudos).

Recomendação preliminar: Windows x64 homologado, 8 núcleos, 32 GB RAM, SSD de sistema 256 GB e SSD de dados 1 TB, Ethernet, UPS, backup em dispositivo independente. Python 3.14.10 x64 e DuckDB 1.5.6 conforme ambiente de origem; driver Microsoft ODBC 18 para SQL Server. Autorizar instalação de dependências e acesso SQL TCP 52926 ao servidor 192.168.1.230. Não expor API ou interface à rede sem autenticação e aprovação TI/TA. Não desabilitar proteções corporativas.

## 2. Preparação na origem (sem interromper CDC)
Registrar versão Git, dependências e status da aplicação. Executar no projeto:
```powershell
git status --short
git log -1 --oneline
python --version
python -m pip freeze | Set-Content -Encoding ascii requirements-migration.lock.txt
Invoke-RestMethod http://127.0.0.1:8765/api/v3/status | ConvertTo-Json -Depth 10
Invoke-RestMethod http://127.0.0.1:8765/api/storage/status | ConvertTo-Json -Depth 10
```
Preservar a versão instalada real, inclusive alterações locais. Revisar dependências com caminhos locais no lock. Guardar .env.central em transferência protegida, nunca em Git ou ZIP compartilhado. Registrar os checkpoints e validar janela CDC de cada capture instance com DBA. Não reiniciar CDC nem zerar LSN. Planejar janela de parada muito inferior à retenção CDC efetiva (verificar os quatro bancos).

## 3. Cópia consistente e não destrutiva
Parar Streamlit e serviço central com Ctrl+C e confirmar encerramento dos processos responsáveis. Manter SQL Agent e CDC ativos. Não copiar DuckDB aberto. Preservar todos os arquivos de dados, inclusive WAL eventualmente existente; se houver WAL após encerramento, investigar e validar recuperação antes da migração. Copiar para diretório novo e vazio em destino autorizado, nunca usar /MIR, /MOVE ou /PURGE. Manter origem intacta. Não executar dois coletores sobre a mesma linhagem durante o corte.

Inventário obrigatório:
- Código instalado, sources.json, requirements-migration.lock.txt, .env.central protegido.
- data/central_service_test.duckdb (eventos, checkpoints, manifesto, recibos e marcadores de processamento).
- data/equipment_analytics/ (quatro bancos e estudos).
- data/archive/ (históricos e caminhos relativos ao manifesto).
- Outros dados locais necessários, logs e documentação de operação; não copiar .venv-1.

Exemplo de cópia do diretório data para uma área de migração nova, em unidade previamente identificada e autorizada:
```powershell
$src = (Resolve-Path .\data).Path
$dst = 'E:\IA_migracao_20261207\data' # exemplo: ajustar
if (Test-Path -LiteralPath $dst) { throw 'Destino existente' }
robocopy $src $dst /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /XJ
if ($LASTEXITCODE -ge 8) { throw 'Falha na copia' }
Get-ChildItem -LiteralPath $src -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($src.Length + 1)
    $target = Join-Path $dst $rel
    if (!(Test-Path -LiteralPath $target -PathType Leaf)) { throw "Ausente: $rel" }
    if ((Get-FileHash -LiteralPath $_.FullName).Hash -ne (Get-FileHash -LiteralPath $target).Hash) { throw "Hash divergente: $rel" }
}
```
Verificar também inventário e contagem de arquivos. Não usar o HD de backup como área de migração fora de Industrial_Analytics sem autorização. Se usar esse HD, criar subdiretório exclusivo dentro da raiz autorizada e respeitar capacidade e reserva. Não apagar a origem após a cópia.

## 4. Instalação no PC industrial
Criar pasta dedicada, por exemplo D:\Industrial_Analytics_App, em volume aprovado. Transferir código e dados verificados, mantendo a estrutura relativa. Instalar Python e ODBC via TI. No PowerShell dentro da pasta:
```powershell
py -3.14 -m venv .venv-1
.\.venv-1\Scripts\python.exe -m pip install -r requirements-migration.lock.txt
.\.venv-1\Scripts\python.exe -m pip check
.\.venv-1\Scripts\python.exe -c "import duckdb,pyodbc; print(duckdb.__version__); print(pyodbc.drivers())"
Test-NetConnection 192.168.1.230 -Port 52926
```
Se lock não for compatível, resolver em ambiente de teste com requirements-final.txt e validar versões antes do corte. Não atualizar dependências automaticamente. Uso do executável direto dispensa alteração da política de execução PowerShell.

## 5. Configuração
Editar .env.central efetivo, preservando credenciais e sem duplicar chaves. Não substituir pelo template. Conferir caminhos antes de iniciar; caminho incorreto pode criar banco vazio. Exemplo para manter todos os dados sob a raiz do projeto:
```dotenv
CENTRAL_DUCKDB_PATH=data/central_service_test.duckdb
CENTRAL_ANALYTICS_PATH=data/equipment_analytics
CENTRAL_ARCHIVE_PATH=data/archive
CENTRAL_ENABLE_ACQUISITION=false
CENTRAL_PORT=8765
CENTRAL_POLL_SECONDS=60
CENTRAL_BATCH_SIZE=1000
CENTRAL_STORAGE_PROFILE=engineering
CENTRAL_RAW_RETENTION_DAYS=2
CENTRAL_ANALYTICS_RETENTION_DAYS=90
CENTRAL_MIN_FREE_DISK_GB=20
CENTRAL_MIN_FREE_RAM_GB=3
CENTRAL_MAX_CPU_PERCENT=75
CENTRAL_ARCHIVE_BATCH_SIZE=1000
CENTRAL_ENABLE_BACKUP=false
CENTRAL_ENABLE_ARCHIVING=false
CENTRAL_ENABLE_AUTO_PURGE=false
CENTRAL_ALLOW_PURGE_BEFORE_BACKUP=false
```
O modo sem aquisição ainda pode processar eventos locais pendentes. Para teste estritamente imutável, utilizar cópia descartável. Conferir sources.json: PET dbo_PZ_PET; SIG01/02/03 dbo_PZ_SIG_01_v2, dbo_PZ_SIG_02_v2, dbo_PZ_SIG_03_v2 (confirmar instâncias efetivas com DBA). Manter credenciais por fonte e permissões mínimas de leitura CDC.

### Destino fixo do histórico externo
Exemplo: E:/Industrial_Analytics. O código atual aceita CENTRAL_BACKUP_MODE=fixed e CENTRAL_BACKUP_PATH absoluto. Copiar o diretório autorizado com backup_identity.json e verificar todos os hashes antes de usar a mesma identidade e recibos. Não apontar para uma pasta vazia com a identidade antiga: recibos existentes fariam o motor ignorar arquivos ausentes. Para novo destino independente, gerar novo UUID e validar ressincronização completa. Nunca sobrescrever identidade existente. Configurar CENTRAL_BACKUP_ID correspondente, CENTRAL_BACKUP_MAX_SIZE_GB=150 e CENTRAL_BACKUP_MIN_FREE_GB=50 inicialmente, ajustar após dimensionamento. Habilitar CENTRAL_ENABLE_BACKUP=true somente após validação. O modo fixed não procura outras letras. O modo removable procura a pasta pelo nome e UUID nas unidades D: a Z:. A rotina atual verifica a cada 60 segundos e copia até 20 arquivos por ciclo; não implementa agenda mensal nem backup integral automático. Um volume no mesmo disco físico não constitui backup independente.

## 6. Testes e corte
Com serviço parado, executar em ambiente de teste:
```powershell
.\.venv-1\Scripts\python.exe -m unittest discover -s tests -p test_storage.py -v
.\.venv-1\Scripts\python.exe -m unittest discover -s tests -p test_backup_v11.py -v
.\.venv-1\Scripts\python.exe -m unittest discover -s tests -p test_final.py -v
```
Esperado: 6 testes aprovados. Confirmar que a origem está parada, que os checkpoints copiados são compatíveis com min/max LSN atuais e que não houve perda de janela CDC. Se incompatíveis, parar e investigar com DBA; não resetar checkpoint. Alterar CENTRAL_ENABLE_ACQUISITION=true. Iniciar em terminais separados:
```powershell
.\.venv-1\Scripts\python.exe -m central_service
```
```powershell
.\.venv-1\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
```
Abrir http://127.0.0.1:8501. API local http://127.0.0.1:8765. Consultar /api/v3/status, /api/storage/status e /api/storage/diagnostics. Validar quatro fontes, avanço dos timestamps e LSNs, contagens históricas, catálogo, fórmulas e estudos. Verificar SIG01 separadamente: atraso observado de aproximadamente 4h13min e 17.249 pendências no último teste. Não aprovar operação contínua enquanto a fila crescer persistentemente.

## 7. Operação contínua e critérios de aceite
Configurar com TI duas tarefas no Agendador do Windows sob conta dedicada sem privilégios administrativos, iniciadas no boot, com diretório de trabalho do projeto, executável Python absoluto e argumentos acima. Impedir instâncias duplicadas, configurar reinício em falha e logs, testar reinicialização e encerramento gracioso. Não armazenar senhas em argumentos. Manter interface e API locais até implantação de autenticação, TLS, firewall e controle de acesso.

Critérios propostos: 72h de teste inicial e 7 dias de observação sob produção representativa; quatro fontes avançando, nenhuma perda de janela CDC, filas sem crescimento sustentado, recuperação após reinício, backup e restauração isolada dos cinco bancos e metadados, SHA-256 dos históricos, reserva de disco respeitada. Medir crescimento físico líquido diário; autonomia = (espaço livre - reserva)/crescimento diário. Com 136,62 GiB livres e reserva 20 GiB, limite para 60 dias é aproximadamente 1,94 GiB/dia. Não considerar autonomia comprovada até medir retenção e reutilização de blocos. Manter exclusão RAW desabilitada até homologação específica, incluindo proteção de pendências, integridade local e política de backup. Não excluir Analytics.

## 8. Backup e recuperação
Até existir snapshot automático consistente, programar janela mensal para parar os dois processos e copiar os cinco bancos, arquivos de arquivo histórico, manifesto, checkpoints e configuração protegida para uma pasta de snapshot nova, com hashes e inventário. Retomar serviço antes de esgotar janela CDC. Validar restauração em ambiente isolado, sem aquisição e sem acesso de escrita ao SQL. O backup Parquet atual não substitui esse snapshot. Preservar originais e cópias externas; nunca sincronizar destrutivamente. A política de purge antes do backup foi aceita para engenharia, mas implica risco de perda de até um mês ou mais em falha do SSD; não habilitar até homologação. Não usar a aplicação como única fonte de liberação sanitária.

## 9. Rollback
Se houver falha, parar serviço e UI no novo PC. Preservar seus bancos e logs. Se o novo coletor já avançou, avaliar transferência consistente dos bancos/checkpoints novos para a origem ou replay desde o checkpoint antigo somente se a janela CDC ainda contiver todos os eventos e os estudos novos estiverem preservados. Não misturar checkpoints e bancos de momentos distintos. Retomar apenas um coletor. Se houver lacuna CDC, acionar DBA e registrar perda potencial; não mascarar com reset.

## 10. Limitações e registro de aceite
Base analisada: central_service/config.py, analytics_store.py, __main__.py, requirements-final.txt do ZIP base; storage/backup.py e engine.py do candidato; logs e testes fornecidos. Não houve instalação real no PC industrial nem auditoria completa de segurança. Recibos de backup não revalidam automaticamente arquivos já copiados; falta verificação periódica e snapshot integral automático. Teste de reconexão confirmado pelo operador; registrar hash explícito do SIG02. Retenção automática, autonomia e recuperação integral ainda pendentes. Registrar data, versão Git, responsável TI/TA, responsável Automação, evidências e decisão de aceite antes de liberar produção.
