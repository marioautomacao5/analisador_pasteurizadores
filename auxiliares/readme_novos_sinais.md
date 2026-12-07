Procedimento padrão — inclusão de novos sinais (arquitetura central V3)
Atualização: 07/12/2026
Aplicação: PET, SIG01, SIG02 e SIG03
Prioridade: continuidade da aquisição, preservação do histórico e inclusão incremental de colunas.
1. Arquitetura vigente
SQL Server / CDC (quatro equipamentos)
  -> central_service (aquisição incremental)
  -> data/central_service_test.duckdb (cdc_events, acquisition_checkpoint)
  -> processamento analítico automático
  -> data/equipment_analytics/{PET,SIG01,SIG02,SIG03}.duckdb
  -> API REST / Streamlit
O procedimento histórico de 02/12, reproduzido no apêndice, refere-se à arquitetura anterior. Não utilizar python app.py, exclusão de checkpoint ou alterações manuais de process_samples como rotina na V3. O processamento em central_service/analytics_store.py detecta campos do payload, amplia o esquema e atualiza o catálogo. Campos _Quality podem existir fisicamente, mas não devem ser habilitados como sinais operacionais; validar is_analytical. Contagens de catálogo não equivalem necessariamente a sinais operacionais.
2. Preparação e inventário
Registrar equipamento, nomes exatos dos novos campos, tipos SQL, unidades, semântica, horário da alteração e responsável. Confirmar espaço livre, backup recuperável, retenção CDC e permissões do coletor. Não modificar a tabela do supervisório apenas para atender à análise. A alteração na origem deve ser autorizada e coordenada com automação/DBA.

Executar no banco afetado (exemplo SIG01; adaptar banco, tabela, instância e role para cada equipamento):
USE BD_Instrumentos_PZ_SIG_01;
GO
SELECT capture_instance, start_lsn, role_name, supports_net_changes,
       index_name, filegroup_name
FROM cdc.change_tables
WHERE source_object_id = OBJECT_ID(N'dbo.PZ_SIG_01');

SELECT c.name, TYPE_NAME(c.user_type_id) AS tipo, c.max_length,
       c.precision, c.scale, c.is_nullable
FROM sys.columns c
WHERE c.object_id = OBJECT_ID(N'dbo.PZ_SIG_01')
ORDER BY c.column_id;

EXEC sys.sp_cdc_get_captured_columns @capture_instance=N'dbo_PZ_SIG_01';
Uma instância CDC não passa automaticamente a capturar novas colunas adicionadas à tabela. SQL Server permite até duas instâncias por tabela. Se já existirem duas, identificar a ativa pelo sources.json e validar a possibilidade de retirar a inativa antes de criar outra; nunca excluir uma instância sem verificar consumidores, retenção e necessidade de recuperação. Se a ativa for _v2, escolher outro nome livre, por exemplo _v3.
3. Criar a nova instância sem remover a anterior
Exemplo da migração executada em 07/12:
USE BD_Instrumentos_PZ_SIG_01;
GO
EXEC sys.sp_cdc_enable_table @source_schema=N'dbo',
 @source_name=N'PZ_SIG_01', @capture_instance=N'dbo_PZ_SIG_01_v2',
 @role_name=N'cdc_reader_sig01', @supports_net_changes=0;
GO
USE BD_Instrumentos_PZ_SIG_02;
GO
EXEC sys.sp_cdc_enable_table @source_schema=N'dbo',
 @source_name=N'PZ_SIG_02', @capture_instance=N'dbo_PZ_SIG_02_v2',
 @role_name=N'cdc_reader_sig02', @supports_net_changes=0;
GO
USE BD_Instrumentos_PZ_SIG_03;
GO
EXEC sys.sp_cdc_enable_table @source_schema=N'dbo',
 @source_name=N'PZ_SIG_03', @capture_instance=N'dbo_PZ_SIG_03_v2',
 @role_name=N'cdc_reader_sig03', @supports_net_changes=0;
GO
Executar somente para equipamentos afetados e instâncias ainda inexistentes. Preservar role e demais opções relevantes da captura anterior. Omitir @captured_column_list captura as colunas elegíveis da estrutura atual; se houver política de seleção explícita, preservar essa política e acrescentar os novos campos. Confirmar a lista com sp_cdc_get_captured_columns para a nova instância e testar acesso com o login real do coletor.
4. Validar captura e recuperar falhas, se necessário
Em cada banco afetado:
SELECT DB_NAME() AS banco, capture_instance,
 sys.fn_cdc_get_min_lsn(capture_instance) AS min_lsn,
 sys.fn_cdc_get_max_lsn() AS max_lsn,
 sys.fn_cdc_map_lsn_to_time(sys.fn_cdc_get_max_lsn()) AS ultimo_horario
FROM cdc.change_tables;
SELECT TOP (10) entry_time,error_number,error_message
FROM sys.dm_cdc_errors ORDER BY entry_time DESC;
SELECT TOP (5) * FROM sys.dm_cdc_log_scan_sessions ORDER BY session_id DESC;
Repetir após 30–60 segundos com a origem gravando. Job em execução não garante progresso. MIN nulo/zero ou MAX estacionário exige investigação antes da migração.
4.1. Erros 241, 22859 e 22860 durante DDL
Em 07/12, a captura manual com idioma inglês permitiu superar o trecho problemático do log. Trata-se de recuperação observada, não de comprovação definitiva da causa. Não alterar idioma global, recovery model ou reiniciar SQL Server como primeira ação.

Com autorização do DBA, parar o job de captura do banco afetado (se estiver executando), confirmar parada e usar uma conexão SSMS exclusiva:
USE BD_Instrumentos_PZ_SIG_01;
GO
SET LANGUAGE us_english;
SET DATEFORMAT mdy;
GO
DECLARE @resultado INT;
EXEC @resultado=sys.sp_cdc_scan @maxtrans=500,@maxscans=10,
 @continuous=0,@pollinginterval=0;
SELECT @resultado AS resultado;
GO
sp_cdc_scan é procedimento interno; utilizar apenas como intervenção excepcional supervisionada, não como coletor permanente. Confirmar avanço do MAX e inicialização da nova instância. Desconectar completamente a sessão manual antes de reiniciar o job. Repetir somente nos bancos afetados. Se a falha persistir, investigar com DBA e avaliar atualização homologada do SQL Server.
4.2. Erro 22903 — sessão concorrente
No incidente SIG, a sessão SSMS 97 permaneceu associada a sp_replcmds nos três bancos, mesmo em estado sleeping. Os jobs repetiam 22903 a cada minuto. Identificar o ID informado no erro atual, não reutilizar 97 automaticamente.
USE master;
SELECT @@SPID AS sessao_atual;
SELECT session_id,login_name,program_name,host_name,status,
 open_transaction_count,login_time
FROM sys.dm_exec_sessions WHERE session_id=97; -- substituir pelo ID atual
Preferir fechar/desconectar a janela de diagnóstico. Somente se necessário, após confirmar identidade, ausência de transações abertas, autorização e que não é sessão do supervisório nem a sessão atual, executar KILL <ID confirmado> em outra conexão. Não encerrar sessões desconhecidas.

Reiniciar a captura no banco afetado:
USE BD_Instrumentos_PZ_SIG_01;
GO
-- Executar stop somente se o job estiver ativo:
EXEC sys.sp_cdc_stop_job @job_type=N'capture';
GO
-- Após confirmar parada:
EXEC sys.sp_cdc_start_job @job_type=N'capture';
GO
Erro 22022 ao parar um job já parado não exige nova intervenção: confirmar estado e iniciar. Repetir para os outros bancos afetados. Verificar MAX e novos erros. Não interromper E3, PET ou cleanup sem necessidade.
5. Parar aplicação e realizar backup
Consultar status antes da parada. Encerrar Streamlit e serviço central com Ctrl+C e aguardar saída completa. Manter CDC SQL ativo. Na raiz do projeto, com ambiente virtual ativo:
$ErrorActionPreference = 'Stop'
$backup = ".\backups\cdc_migration_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
New-Item -ItemType Directory -Path $backup -Force
Copy-Item .\data "$backup\data" -Recurse
Copy-Item .\sources.json "$backup\sources.json"
Write-Host "Backup: $backup"
Confirmar espaço, arquivos copiados e possibilidade de restauração. Proteger separadamente .env.central caso seja necessário copiá-lo (contém credenciais). Confirmar caminho real do banco pelo status da API; o caminho abaixo é o usado em 07/12.
python -c "import duckdb; c=duckdb.connect('data/central_service_test.duckdb',read_only=True); print(c.execute('SELECT source_id,capture_instance,hex(last_lsn) AS last_lsn,updated_at FROM acquisition_checkpoint ORDER BY source_id,capture_instance').fetchdf().to_string(index=False)); c.close()"
6. Validar continuidade do LSN
Para cada fonte, usar o checkpoint definitivo após parada (exemplo histórico SIG01, substituir pelos valores atuais):
USE BD_Instrumentos_PZ_SIG_01;
GO
DECLARE @cp binary(10)=0x000099E80004F3E20004;
DECLARE @min binary(10)=sys.fn_cdc_get_min_lsn(N'dbo_PZ_SIG_01_v2');
DECLARE @max binary(10)=sys.fn_cdc_get_max_lsn();
DECLARE @next binary(10)=sys.fn_cdc_increment_lsn(@cp);
SELECT @cp AS checkpoint_python,@next AS proximo_lsn,@min AS min_lsn,@max AS max_lsn,
 CASE WHEN @min IS NULL OR @min=0x00000000000000000000 OR @max IS NULL OR @next IS NULL
 THEN 'INVALIDO' WHEN @next>=@min AND @cp<=@max THEN 'COMPATIVEL'
 ELSE 'INCOMPATIVEL' END AS status;
Só prosseguir se todas as fontes forem compatíveis e pertencerem à mesma continuidade do log. Se o próximo LSN estiver antes do mínimo, manter a captura antiga e recuperar o intervalo por ela antes de migrar; se indisponível, investigar perda de janela. Não avançar ou apagar checkpoint para ocultar lacuna. Se checkpoint igual ao MAX, aguardar novos eventos.
7. Migrar checkpoints e configuração
O script abaixo é um modelo reutilizável para a V3. Ajustar a lista para os equipamentos afetados e os LSNs efetivamente validados. Os valores preenchidos são os do incidente de 07/12, não valores para uma migração futura. Executar com serviço desligado, backup confirmado e limites SQL recém-validados. Preserva checkpoints antigos; não altera eventos ou amostras.
@'
import duckdb
import json
from pathlib import Path

migration = [
    ('SIG01','dbo_PZ_SIG_01','dbo_PZ_SIG_01_v2','000099E80004F3E20004'),
    ('SIG02','dbo_PZ_SIG_02','dbo_PZ_SIG_02_v2','000007390003B2030004'),
    ('SIG03','dbo_PZ_SIG_03','dbo_PZ_SIG_03_v2','0000074B00025291000A'),
]
path = Path('sources.json')
db = Path('data/central_service_test.duckdb')
if not db.is_file():
    raise RuntimeError('Banco inexistente; verificar caminho')
sources = json.loads(path.read_text(encoding='utf-8-sig'))
for sid, old, new, expected in migration:
    matches = [s for s in sources if s['source_id'] == sid]
    if len(matches) != 1 or matches[0]['capture_instance'] not in (old,new):
        raise RuntimeError(f'Configuracao inesperada: {sid}')
    matches[0]['capture_instance'] = new

tmp = path.with_suffix('.json.tmp')
tmp.write_text(json.dumps(sources,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
conn = duckdb.connect(str(db))
try:
    conn.execute('BEGIN TRANSACTION')
    try:
        for sid, old, new, expected in migration:
            row = conn.execute('SELECT last_lsn FROM acquisition_checkpoint WHERE source_id=? AND capture_instance=?',[sid,old]).fetchone()
            if not row or row[0] is None or bytes(row[0]).hex().upper()!=expected.upper():
                raise RuntimeError(f'Checkpoint original inesperado: {sid}')
            target = conn.execute('SELECT last_lsn FROM acquisition_checkpoint WHERE source_id=? AND capture_instance=?',[sid,new]).fetchone()
            if target is None:
                conn.execute('INSERT INTO acquisition_checkpoint (source_id,capture_instance,last_lsn,updated_at) VALUES (?,?,?,CURRENT_TIMESTAMP)',[sid,new,row[0]])
            elif target[0] is None or bytes(target[0])!=bytes(row[0]):
                raise RuntimeError(f'Checkpoint novo diferente: {sid}; nao sobrescrever')
            print(sid, old, '->', new, expected)
        conn.execute('COMMIT')
    except Exception:
        conn.execute('ROLLBACK')
        raise
finally:
    conn.close()
tmp.replace(path)
print('Migracao concluida; conferir checkpoints e sources.json')
'@ | python -
if ($LASTEXITCODE -ne 0) { throw 'Migracao falhou; nao iniciar servico' }
A transação protege os checkpoints, mas a troca do JSON é uma operação separada. Se falhar após o commit, manter serviço parado, conferir os checkpoints e repetir somente após confirmar que não avançaram; o modelo aceita checkpoints novos iguais aos originais. Não reiniciar com configuração parcial. Conferir Get-Content .\sources.json e repetir consulta offline dos checkpoints. PET deve permanecer inalterado se não estiver na lista.
8. Reiniciar e validar aquisição
Confirmar CENTRAL_ENABLE_ACQUISITION=true em .env.central. Iniciar em terminais separados:
python -m central_service
python -m streamlit run dashboard.py --server.port 8501
Invoke-RestMethod 'http://127.0.0.1:8765/api/v1/sources' | ConvertTo-Json -Depth 10
$status = Invoke-RestMethod 'http://127.0.0.1:8765/api/v1/status'
$status.checkpoints | Sort-Object source_id,capture_instance | Format-Table source_id,capture_instance,last_lsn,updated_at -AutoSize
Invoke-RestMethod 'http://127.0.0.1:8765/api/v3/status' | Format-Table source_id,eligible,processed,pending,samples,valid,signals -AutoSize
Repetir após alguns ciclos. Confirmar caminho do banco, instâncias ativas, avanço dos novos checkpoints, estabilidade dos antigos, continuidade PET e respostas HTTP 200. pending é fila analítica, não atraso CDC; valid indica validade do timestamp, não qualidade industrial. WinError 10054 isolado durante encerramento não impede operação se a API reiniciar normalmente; investigar se recorrente.
9. Validar novos sinais e integridade
A V3 amplia automaticamente process_samples e signal_mapping ao consumir eventos novos. Não editar scripts legados nem recriar tabelas. Aguardar processamento suficiente, especialmente SIG01. Na interface, selecionar equipamento e conferir cada nome exato no catálogo e Explorador de sinais, com intervalo posterior à migração. Conferir tipo, unidade, valores nulos, faixa física e semântica. Não interpretar NULL como zero. Validar sinais lógicos com estados reais do equipamento; não usar sinal isolado como prova de produção.

Para auditoria SQL local, parar o serviço e usar conexão somente leitura (ou cópia consistente offline). Exemplos DuckDB, substituir nome do sinal e fonte:
-- Banco central: presença de campo em eventos da nova instância
SELECT count(*) AS eventos,
 count(*) FILTER (WHERE json_exists(payload,'$.NOVO_SINAL')) AS com_campo
FROM cdc_events WHERE source_id='SIG01'
 AND capture_instance='dbo_PZ_SIG_01_v2' AND operation IN (2,4);
-- Banco analítico do equipamento
DESCRIBE process_samples;
SELECT * FROM signal_mapping;
SELECT count(*) AS amostras, count("NOVO_SINAL") AS preenchidas,
 min("NOVO_SINAL") AS minimo, max("NOVO_SINAL") AS maximo
FROM process_samples WHERE sample_timestamp >= TIMESTAMP '2026-12-07 10:53:58';
SELECT source_start_lsn,source_seqval,source_operation,count(*) AS n
FROM process_samples WHERE source_start_lsn IS NOT NULL
GROUP BY 1,2,3 HAVING count(*)>1;
Adaptar caminho JSON para nomes com caracteres especiais e horário para o corte real. Confirmar tipo inferido (campos inicialmente nulos podem exigir revisão), conversões e ausência de duplicações indevidas. Comparar eventos e amostras na janela de transição; checkpoint avançando sozinho não comprova integridade integral.

Limitação deliberada: copiar o checkpoint preserva continuidade a partir do próximo LSN, mas não preenche novos campos em amostras anteriormente adquiridas pela captura antiga. A deduplicação analítica por LSN/seqval/op impede que simples replay enriqueça essas linhas; o RAW pode duplicar eventos entre instâncias porque a chave inclui a instância. Backfill, se necessário, deve ser projeto separado de atualização por identidade de origem, antes de expirar a retenção CDC. Não executar replay indiscriminado.
10. Encerramento e contingência
Manter instância antiga até validar todos os novos campos, integridade, fila e consumidores. Se necessário retornar à antiga, parar serviço, validar janela e planejar checkpoint de retorno com atenção à sobreposição e deduplicação; não restaurar backup antigo indiscriminadamente. Após aprovação do DBA e confirmação de que nenhum consumidor depende da antiga, remover somente a instância obsoleta (exemplo SIG01):
USE BD_Instrumentos_PZ_SIG_01;
GO
EXEC sys.sp_cdc_disable_table @source_schema=N'dbo',
 @source_name=N'PZ_SIG_01',@capture_instance=N'dbo_PZ_SIG_01';
A remoção elimina dados CDC daquela instância, não a tabela original. Confirmar nova instância e jobs após a remoção. Preservar checkpoints históricos e backups conforme política. Não usar sp_cdc_disable_db para inclusão rotineira de sinais.
11. Registro da execução de 07/12/2026
Fonte	Checkpoint antigo preservado	Checkpoint ativo observado	Horário de atualização
PET	—	000006410000CBE80004	11:00:02
SIG01	000099E80004F3E20004	000099E9000019990003	11:01:10
SIG02	000007390003B2030004	000007390003C8E10004	11:00:47
SIG03	0000074B00025291000A	0000074B00026C0B0004	11:00:47


API confirmou 2.545.315 eventos, sete checkpoints, quatro fontes habilitadas e instâncias SIG _v2 ativas. Recuperação operacional confirmada. Última medição analítica anterior à confirmação: PET 203, SIG01 283, SIG02 215, SIG03 211 sinais cadastrados. A lista exata dos novos campos SIG não foi fornecida; inclusão individual, integridade da transição e remoção das instâncias antigas permanecem pendentes de validação. Backup não foi confirmado por saída de comando no registro disponível.
12. Checklist para futuras inclusões
- [ ] Inventariar novos campos e captura ativa.
- [ ] Criar segunda instância e validar permissões e colunas.
- [ ] Confirmar avanço CDC e ausência de erros novos.
- [ ] Parar aplicação e confirmar backup.
- [ ] Registrar checkpoints definitivos e validar limites LSN.
- [ ] Migrar checkpoints e sources.json.
- [ ] Reiniciar serviço central e Streamlit.
- [ ] Confirmar aquisição de todas as fontes e processamento analítico.
- [ ] Validar cada novo sinal, tipo, valores e integridade da transição.
- [ ] Decidir necessidade de backfill e aprovar retirada da instância antiga.
Apêndice — registro histórico da recuperação PET (02/12/2026)
O conteúdo abaixo é preservado como registro da arquitetura e decisões daquela data. As instruções de reset, scripts legados e tratamento de qualidade não representam o procedimento padrão vigente; prevalecem as seções anteriores.
Recuperação do CDC e inclusão de nova coluna — Pasteurização Analytics
Data: 02/12/2026
Projeto: analisador_pasteurizadores
Banco de origem: SQL Server — BD_Instrumentos_PZ_PET
Tabela de origem: dbo.PZ_PET
Banco analítico: DuckDB — data/analytics.duckdb
1. Objetivo
Documentar a recuperação da aquisição incremental de dados do SQL Server por meio do Change Data Capture (CDC), após uma falha no processo de leitura do log.

A recuperação teve como objetivos:
- Restabelecer a captura CDC da tabela dbo.PZ_PET.
- Manter a nova coluna ADM_PROD_ENCHEDORA na captura.
- Preservar os dados históricos já armazenados no DuckDB.
- Reinicializar somente o checkpoint da aquisição.
- Retomar a leitura incremental sem duplicações.
- Preparar a inclusão da nova coluna nas camadas analíticas.
A arquitetura permanece:
SQL Server
    |
    | CDC
    v
Python - Aquisição incremental
    |
    v
DuckDB
    |
    +-- cdc_events
    |
    +-- process_samples
    |
    +-- signal_mapping
    |
    +-- analytics
Não foi necessário substituir o DuckDB, alterar a tabela original do supervisório ou modificar a arquitetura da aplicação.
2. Identificação do problema
O processo CDC apresentou falhas durante a leitura do log de transações.

O erro principal registrado em sys.dm_cdc_errors foi:
error_number: 241

Falha ao converter data e/ou hora
da cadeia de caracteres.
Também foram registrados erros derivados:
22860 - A verificação de log não processou registros de log de DDL.

22859 - A verificação de log não processou registros de log.
O erro impedia o avanço normal da captura CDC.

Consequentemente, a aplicação Python não conseguia obter um intervalo válido de aquisição.
2.1. Diagnóstico do checkpoint
O checkpoint local estava armazenado na tabela acquisition_checkpoint do DuckDB:
Campo	Valor
capture_instance	dbo_PZ_PET
last_lsn	0x0000062F00030F070003
updated_at	2026-12-02 16:13:23


Posteriormente, a consulta ao SQL Server identificou que o LSN mínimo disponível na captura já estava à frente desse checkpoint.

Isso caracterizava uma janela CDC perdida para o estado anterior da captura.
2.2. Decisão adotada
Como os eventos antigos do CDC não precisavam ser recuperados, foi escolhida a reinicialização completa do CDC no banco de origem.

A decisão preservou:
- A tabela original dbo.PZ_PET.
- Os dados existentes no SQL Server.
- O arquivo analytics.duckdb.
- Os eventos históricos já armazenados em cdc_events.
- As amostras já processadas em process_samples.
- A estrutura do motor analítico.
3. Reinicialização do CDC
Atenção: a desabilitação do CDC no nível do banco remove os objetos e metadados de captura CDC. Ela não apaga os registros da tabela original dbo.PZ_PET.

Como os eventos anteriores do CDC não eram necessários, esse procedimento foi autorizado.
3.1. Conferência da captura existente
Antes da reinicialização, foi consultada a instância CDC:
USE BD_Instrumentos_PZ_PET;
GO

SELECT
    capture_instance,
    object_id,
    source_object_id,
    start_lsn,
    supports_net_changes,
    create_date
FROM cdc.change_tables;
GO
Foi identificada uma única instância:
capture_instance: dbo_PZ_PET
supports_net_changes: 0
A opção supports_net_changes=0 foi mantida porque a tabela não possui chave primária ou índice único adequado para habilitar essa funcionalidade.
3.2. Desabilitação e habilitação do CDC no banco
Foi executado:
USE BD_Instrumentos_PZ_PET;
GO

EXEC sys.sp_cdc_disable_db;
GO

EXEC sys.sp_cdc_enable_db;
GO

SELECT
    name,
    is_cdc_enabled
FROM sys.databases
WHERE name = DB_NAME();
GO
Resultado:
BD_Instrumentos_PZ_PET    1
O CDC foi habilitado novamente no banco.
3.3. Habilitação da captura na tabela
Em seguida, foi criada novamente a instância CDC da tabela:
USE BD_Instrumentos_PZ_PET;
GO

EXEC sys.sp_cdc_enable_table
    @source_schema = N'dbo',
    @source_name = N'PZ_PET',
    @role_name = NULL,
    @supports_net_changes = 0;
GO
O SQL Server confirmou a criação e inicialização dos jobs:
Trabalho 'cdc.BD_Instrumentos_PZ_PET_capture'
iniciado com êxito.

Trabalho 'cdc.BD_Instrumentos_PZ_PET_cleanup'
iniciado com êxito.
A nova captura foi criada com:
capture_instance: dbo_PZ_PET
start_lsn: 0x0000062F00038403017A
supports_net_changes: 0
captured_columns: 203
A nova instância passou a capturar a estrutura atual da tabela, incluindo a coluna ADM_PROD_ENCHEDORA, que já estava presente na origem.
4. Validação da nova captura CDC
Após a habilitação, foram consultados os limites LSN:
USE BD_Instrumentos_PZ_PET;
GO

SELECT
    sys.fn_cdc_get_min_lsn(N'dbo_PZ_PET') AS min_lsn,
    sys.fn_cdc_get_max_lsn() AS max_lsn;
GO
Resultado observado:
min_lsn:
0x0000062F00038403017A

max_lsn:
0x0000062F0003960C0003
O LSN máximo avançou além do mínimo, indicando que a nova captura estava progredindo.
4.1. Validação das sessões de leitura
SELECT TOP (5)
    session_id,
    start_time,
    end_time,
    scan_phase,
    error_count,
    tran_count,
    log_record_count
FROM sys.dm_cdc_log_scan_sessions
ORDER BY session_id DESC;
Resultado observado:
scan_phase: Done
error_count: 0
As sessões estavam sendo concluídas sem erros.
4.2. Consulta dos erros CDC
SELECT TOP (10)
    entry_time,
    error_number,
    error_message
FROM sys.dm_cdc_errors
ORDER BY entry_time DESC;
Resultado:
Nenhum registro retornado.
4.3. Estado do job de captura
O job cdc.BD_Instrumentos_PZ_PET_capture estava habilitado, com agendamento ativo.

O agente de captura voltou a executar normalmente.
5. Reinicialização do checkpoint no DuckDB
A nova captura CDC possui um novo LSN inicial.

Entretanto, o DuckDB ainda armazenava o checkpoint da captura anterior:
Checkpoint antigo:
0x0000062F00030F070003

Novo min_lsn:
0x0000062F00038403017A
O CheckpointManager identificou corretamente que o checkpoint estava fora da janela disponível:
if from_lsn < min_lsn:
    raise RuntimeError(
        "JANELA CDC PERDIDA: o checkpoint está "
        "fora da retenção disponível."
    )
Esse comportamento foi mantido. Não foi removida a proteção contra perda silenciosa de dados.
5.1. Estratégia adotada
Foi decidido excluir somente o registro do checkpoint da instância dbo_PZ_PET.

Com isso, a próxima execução do coletor utiliza o LSN mínimo disponível e o LSN máximo atual.

O método já existente em CheckpointManager trata essa situação:
if last_checkpoint is None:
    return min_lsn, max_lsn
5.2. Parar a aplicação
Antes da alteração, a aplicação foi interrompida com:
Ctrl + C
Isso evita concorrência entre a aplicação e o procedimento de manutenção do DuckDB.
5.3. Excluir somente o checkpoint antigo
Foi executado no PowerShell:
@'
import duckdb
from config.settings import DUCKDB_PATH

conn = duckdb.connect(str(DUCKDB_PATH))

try:
    conn.execute("BEGIN TRANSACTION")

    conn.execute("""
        DELETE FROM acquisition_checkpoint
        WHERE capture_instance = 'dbo_PZ_PET'
    """)

    conn.execute("COMMIT")

    print("Checkpoint antigo removido com sucesso.")

    print("\nCHECKPOINTS RESTANTES:")
    print(
        conn.execute("""
            SELECT *
            FROM acquisition_checkpoint
        """).fetchdf().to_string(index=False)
    )

except Exception:
    conn.execute("ROLLBACK")
    raise

finally:
    conn.close()
'@ | python -
Importante: não foram removidos registros de cdc_events, process_samples ou das tabelas analíticas.

A exclusão foi restrita à tabela acquisition_checkpoint.
6. Retomada da aquisição incremental
Após a reinicialização do checkpoint, a aplicação foi iniciada novamente:
python app.py
O coletor identificou a ausência de checkpoint e iniciou a leitura a partir do novo limite mínimo CDC.
6.1. Primeira aquisição
Resultado registrado:
2026-12-02 17:08:10

Iniciando intervalo CDC:
0000062f00038403017a
até
0000062f00039e490003

Lidos: 389
Inseridos: 389
Duplicados: 0
Lotes: 1
Status: sucesso
A primeira aquisição recuperou 389 eventos disponíveis no novo intervalo.
6.2. Segunda aquisição
2026-12-02 17:09:10

Iniciando intervalo CDC:
0000062f00039e490004
até
0000062f0003a0050003

Lidos: 60
Inseridos: 60
Duplicados: 0
Lotes: 1
Status: sucesso
6.3. Terceira aquisição
2026-12-02 17:10:10

Iniciando intervalo CDC:
0000062f0003a0050004
até
0000062f0003a1a80003

Lidos: 60
Inseridos: 60
Duplicados: 0
Lotes: 1
Status: sucesso
6.4. Resumo da recuperação
Indicador	Resultado
Eventos da primeira aquisição	389
Eventos da segunda aquisição	60
Eventos da terceira aquisição	60
Total lido	509
Total inserido	509
Duplicados	0
Falhas de aquisição	0
Status	Sucesso


A aplicação voltou a executar a aquisição incremental com intervalo aproximado de 60 segundos.

O checkpoint é atualizado somente depois que a leitura completa do intervalo termina e a transação DuckDB é confirmada.

Conclusão: aquisição CDC restabelecida, com avanço contínuo dos LSNs e sem duplicações nos ciclos apresentados.
7. Próxima etapa: incorporar a nova coluna ao banco analítico
A coluna ADM_PROD_ENCHEDORA já está presente na captura CDC, mas ainda é necessário garantir sua disponibilidade nas camadas de processamento e análise.

A inclusão deve ser feita de forma incremental, preservando o histórico existente.
7.1. Arquitetura de processamento
O fluxo esperado será:
SQL Server - dbo.PZ_PET
        |
        v
CDC - dbo_PZ_PET
        |
        v
cdc_events
        |
        | Payload JSON
        v
process_samples
        |
        +-- ADM_PROD_ENCHEDORA
        |
        +-- ADM_PROD_ENCHEDORA_Quality
        |
        v
Camada Analytics
        |
        +-- Segmentação de estados
        +-- Condições operacionais
        +-- Indicadores
        +-- Cápsulas
        +-- Estudos de caso
7.2. Etapa 1 — confirmar a coluna no payload CDC
Antes de alterar o processamento, verificar se os novos eventos possuem os dois campos:
ADM_PROD_ENCHEDORA
ADM_PROD_ENCHEDORA_Quality
A consulta deve examinar o JSON armazenado em cdc_events.

Exemplo de verificação:
SELECT
    event_key,
    payload
FROM cdc_events
ORDER BY received_at DESC
LIMIT 10;
Confirmar:
- Se ADM_PROD_ENCHEDORA está presente.
- Se ADM_PROD_ENCHEDORA_Quality está presente.
- Se os valores são recebidos corretamente.
- Se existem valores nulos.
- Se os tipos recebidos são compatíveis com a conversão esperada.
A coluna de origem foi identificada como INT NULL. A coluna de qualidade também deve ter seu tipo confirmado antes de definir a conversão definitiva.
7.3. Etapa 2 — atualizar o catálogo de sinais
Arquivo envolvido:
processing/signal_mapping.py
Incluir os novos sinais no catálogo:
Sinal	Descrição	Tipo esperado
ADM_PROD_ENCHEDORA	Admissão de produto na enchedora	INT
ADM_PROD_ENCHEDORA_Quality	Qualidade do sinal de admissão	Confirmar na origem


A qualidade do sinal deve ser tratada separadamente do valor do processo.

Não interpretar um valor nulo ou um sinal inválido como confirmação de válvula fechada ou ausência de admissão.
7.4. Etapa 3 — atualizar a estrutura de process_samples
Arquivo envolvido:
processing/process_samples.py
A tabela process_samples deverá receber as novas colunas.

Antes de alterar, verificar o esquema atual:
DESCRIBE process_samples;
Se os campos ainda não existirem, incluir por meio de migração compatível:
ALTER TABLE process_samples
ADD COLUMN ADM_PROD_ENCHEDORA INTEGER;

ALTER TABLE process_samples
ADD COLUMN ADM_PROD_ENCHEDORA_Quality INTEGER;
O tipo da coluna de qualidade deve ser ajustado conforme a definição efetiva da origem.

A migração deve ser idempotente: verificar se a coluna já existe antes de executar o ALTER TABLE.

Não recriar a tabela process_samples e não apagar as amostras existentes.
7.5. Etapa 4 — atualizar a extração do JSON
No processamento dos eventos CDC, incluir a extração dos novos campos.

Exemplo conceitual:
TRY_CAST(
    json_extract_string(
        payload,
        '$.ADM_PROD_ENCHEDORA'
    ) AS INTEGER
) AS ADM_PROD_ENCHEDORA
E, após confirmar o tipo de origem:
TRY_CAST(
    json_extract_string(
        payload,
        '$.ADM_PROD_ENCHEDORA_Quality'
    ) AS INTEGER
) AS ADM_PROD_ENCHEDORA_Quality
A extração deverá seguir o padrão já utilizado para as demais tags.

Manter:
- Conversão segura com TRY_CAST.
- Tratamento de valores nulos.
- Identificação da qualidade do sinal.
- Idempotência pelo event_key.
- Transação DuckDB.
- Separação entre aquisição e processamento analítico.
7.6. Etapa 5 — validar a nova coluna
Após atualizar o processamento, executar uma validação de consistência.

Exemplo:
SELECT
    COUNT(*) AS total_amostras,

    COUNT(ADM_PROD_ENCHEDORA)
        AS valores_preenchidos,

    COUNT(*) - COUNT(ADM_PROD_ENCHEDORA)
        AS valores_nulos,

    MIN(ADM_PROD_ENCHEDORA)
        AS valor_minimo,

    MAX(ADM_PROD_ENCHEDORA)
        AS valor_maximo,

    COUNT(ADM_PROD_ENCHEDORA_Quality)
        AS qualidade_preenchida

FROM process_samples;
Também verificar a distribuição dos valores:
SELECT
    ADM_PROD_ENCHEDORA,
    ADM_PROD_ENCHEDORA_Quality,
    COUNT(*) AS quantidade
FROM process_samples
GROUP BY
    ADM_PROD_ENCHEDORA,
    ADM_PROD_ENCHEDORA_Quality
ORDER BY quantidade DESC;
A validação deverá confirmar que:
- Os valores são convertidos corretamente.
- A qualidade é preservada.
- Não houve perda de amostras anteriores.
- A inclusão não gerou duplicações.
- Os valores nulos são tratados adequadamente.
7.7. Etapa 6 — validar a semântica operacional
A coluna ADM_PROD_ENCHEDORA deve ser investigada antes de ser utilizada como regra definitiva de segmentação.

É necessário determinar se representa:
- Um comando de admissão.
- Uma condição lógica de autorização.
- Uma confirmação de estado.
- Uma indicação de funcionamento da enchedora.
Não assumir que o sinal isoladamente comprova produção efetiva.

Para inferir o estado de produção, cruzar o sinal com:
- Vazão de alimentação.
- Nível do tanque de equilíbrio.
- Estado operacional da enchedora.
- Condição de abertura da válvula de admissão.
- Qualidade dos sinais envolvidos.
A interpretação deve considerar a configuração hidráulica real do pasteurizador.

Quando a válvula de admissão está fechada, o produto pasteurizado pode retornar à entrada do tanque de equilíbrio. Portanto, não se deve inferir produção para a enchedora apenas pela presença de vazão.
8. Próximas etapas do projeto
A sequência recomendada para continuar o desenvolvimento é:
Ordem	Atividade	Objetivo
1	Confirmar os campos no payload CDC	Garantir a captura da nova coluna
2	Atualizar signal_mapping.py	Registrar os novos sinais
3	Migrar process_samples	Disponibilizar as colunas no DuckDB
4	Atualizar process_samples.py	Extrair os novos valores do JSON
5	Validar conversões e qualidade	Garantir consistência dos dados
6	Atualizar consultas analíticas	Tornar os sinais disponíveis para os estudos
7	Investigar a semântica do sinal	Definir sua utilização operacional
8	Atualizar regras de segmentação	Melhorar a inferência de estados


8.1. Objetivo analítico seguinte
A inclusão do sinal permitirá evoluir a segmentação operacional do pasteurizador.

O objetivo é diferenciar:
- Produção efetiva para a enchedora.
- Retorno de produto para o tanque de equilíbrio.
- Circulação ou operação com água.
- Transições entre estados.
- Condições indeterminadas.
A inferência deve combinar sinais físicos e lógicos, sem tratar STEP_NO_UHT ou ADM_PROD_ENCHEDORA isoladamente como prova do estado físico do equipamento.
9. Cuidados operacionais
1. Não desabilitar o CDC sem necessidade.
2. Não excluir a tabela cdc_events para reiniciar a aquisição.
3. Não excluir process_samples para incluir novas colunas.
4. Não atualizar o checkpoint manualmente sem validar os limites LSN.
5. Não avançar o checkpoint antes da conclusão da leitura e da gravação.
6. Não alterar a tabela original do supervisório para atender ao processamento analítico.
7. Manter a retenção CDC compatível com o período máximo em que a aplicação pode ficar desligada.
8. Monitorar sys.dm_cdc_log_scan_sessions e sys.dm_cdc_errors.
9. Validar a qualidade dos sinais antes de utilizá-los nas regras analíticas.
10. Manter a aquisição independente das análises, permitindo que novas funcionalidades sejam desenvolvidas sem alterar o coletor CDC.
10. Estado atual do projeto
Componente	Situação
SQL Server	Operacional
CDC no banco	Habilitado
CDC em dbo.PZ_PET	Habilitado
Nova coluna na captura	Capturada na estrutura de 203 colunas
Job de captura	Executando normalmente
Erros CDC após reinicialização	Nenhum registrado na validação
Checkpoint antigo	Removido
Novo checkpoint	Atualizado pela aplicação após aquisição
cdc_events	Preservada
process_samples	Preservada
DuckDB	Mantido
Aquisição incremental	Restabelecida
Inclusão da nova coluna no banco analítico	Pendente
Validação semântica do sinal	Pendente


Conclusão geral: a recuperação do CDC foi concluída com sucesso em 02/12/2026. A aquisição incremental voltou a operar com o novo LSN inicial, preservando os dados históricos do DuckDB. O próximo trabalho deve se concentrar exclusivamente na evolução do processamento e do esquema analítico para incorporar ADM_PROD_ENCHEDORA e seu respectivo sinal de qualidade