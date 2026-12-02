# Recuperação do CDC e inclusão de nova coluna — Pasteurização Analytics

**Data:** 02/12/2026  
**Projeto:** `analisador_pasteurizadores`  
**Banco de origem:** SQL Server — `BD_Instrumentos_PZ_PET`  
**Tabela de origem:** `dbo.PZ_PET`  
**Banco analítico:** DuckDB — `data/analytics.duckdb`

---

## 1. Objetivo

Documentar a recuperação da aquisição incremental de dados do SQL Server por meio do Change Data Capture (CDC), após uma falha no processo de leitura do log.

A recuperação teve como objetivos:

- Restabelecer a captura CDC da tabela `dbo.PZ_PET`.
- Manter a nova coluna `ADM_PROD_ENCHEDORA` na captura.
- Preservar os dados históricos já armazenados no DuckDB.
- Reinicializar somente o checkpoint da aquisição.
- Retomar a leitura incremental sem duplicações.
- Preparar a inclusão da nova coluna nas camadas analíticas.

A arquitetura permanece:

```text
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
```

**Não foi necessário substituir o DuckDB, alterar a tabela original do supervisório ou modificar a arquitetura da aplicação.**

---

## 2. Identificação do problema

O processo CDC apresentou falhas durante a leitura do log de transações.

O erro principal registrado em `sys.dm_cdc_errors` foi:

```text
error_number: 241

Falha ao converter data e/ou hora
da cadeia de caracteres.
```

Também foram registrados erros derivados:

```text
22860 - A verificação de log não processou registros de log de DDL.

22859 - A verificação de log não processou registros de log.
```

O erro impedia o avanço normal da captura CDC.

Consequentemente, a aplicação Python não conseguia obter um intervalo válido de aquisição.

### 2.1. Diagnóstico do checkpoint

O checkpoint local estava armazenado na tabela `acquisition_checkpoint` do DuckDB:

| Campo | Valor |
|---|---|
| capture_instance | `dbo_PZ_PET` |
| last_lsn | `0x0000062F00030F070003` |
| updated_at | `2026-12-02 16:13:23` |

Posteriormente, a consulta ao SQL Server identificou que o LSN mínimo disponível na captura já estava à frente desse checkpoint.

Isso caracterizava uma janela CDC perdida para o estado anterior da captura.

### 2.2. Decisão adotada

Como os eventos antigos do CDC não precisavam ser recuperados, foi escolhida a reinicialização completa do CDC no banco de origem.

A decisão preservou:

- A tabela original `dbo.PZ_PET`.
- Os dados existentes no SQL Server.
- O arquivo `analytics.duckdb`.
- Os eventos históricos já armazenados em `cdc_events`.
- As amostras já processadas em `process_samples`.
- A estrutura do motor analítico.

---

## 3. Reinicialização do CDC

**Atenção:** a desabilitação do CDC no nível do banco remove os objetos e metadados de captura CDC. Ela não apaga os registros da tabela original `dbo.PZ_PET`.

Como os eventos anteriores do CDC não eram necessários, esse procedimento foi autorizado.

### 3.1. Conferência da captura existente

Antes da reinicialização, foi consultada a instância CDC:

```sql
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
```

Foi identificada uma única instância:

```text
capture_instance: dbo_PZ_PET
supports_net_changes: 0
```

A opção `supports_net_changes=0` foi mantida porque a tabela não possui chave primária ou índice único adequado para habilitar essa funcionalidade.

### 3.2. Desabilitação e habilitação do CDC no banco

Foi executado:

```sql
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
```

Resultado:

```text
BD_Instrumentos_PZ_PET    1
```

O CDC foi habilitado novamente no banco.

### 3.3. Habilitação da captura na tabela

Em seguida, foi criada novamente a instância CDC da tabela:

```sql
USE BD_Instrumentos_PZ_PET;
GO

EXEC sys.sp_cdc_enable_table
    @source_schema = N'dbo',
    @source_name = N'PZ_PET',
    @role_name = NULL,
    @supports_net_changes = 0;
GO
```

O SQL Server confirmou a criação e inicialização dos jobs:

```text
Trabalho 'cdc.BD_Instrumentos_PZ_PET_capture'
iniciado com êxito.

Trabalho 'cdc.BD_Instrumentos_PZ_PET_cleanup'
iniciado com êxito.
```

A nova captura foi criada com:

```text
capture_instance: dbo_PZ_PET
start_lsn: 0x0000062F00038403017A
supports_net_changes: 0
captured_columns: 203
```

A nova instância passou a capturar a estrutura atual da tabela, incluindo a coluna `ADM_PROD_ENCHEDORA`, que já estava presente na origem.

---

## 4. Validação da nova captura CDC

Após a habilitação, foram consultados os limites LSN:

```sql
USE BD_Instrumentos_PZ_PET;
GO

SELECT
    sys.fn_cdc_get_min_lsn(N'dbo_PZ_PET') AS min_lsn,
    sys.fn_cdc_get_max_lsn() AS max_lsn;
GO
```

Resultado observado:

```text
min_lsn:
0x0000062F00038403017A

max_lsn:
0x0000062F0003960C0003
```

O LSN máximo avançou além do mínimo, indicando que a nova captura estava progredindo.

### 4.1. Validação das sessões de leitura

```sql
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
```

Resultado observado:

```text
scan_phase: Done
error_count: 0
```

As sessões estavam sendo concluídas sem erros.

### 4.2. Consulta dos erros CDC

```sql
SELECT TOP (10)
    entry_time,
    error_number,
    error_message
FROM sys.dm_cdc_errors
ORDER BY entry_time DESC;
```

Resultado:

```text
Nenhum registro retornado.
```

### 4.3. Estado do job de captura

O job `cdc.BD_Instrumentos_PZ_PET_capture` estava habilitado, com agendamento ativo.

O agente de captura voltou a executar normalmente.

---

## 5. Reinicialização do checkpoint no DuckDB

A nova captura CDC possui um novo LSN inicial.

Entretanto, o DuckDB ainda armazenava o checkpoint da captura anterior:

```text
Checkpoint antigo:
0x0000062F00030F070003

Novo min_lsn:
0x0000062F00038403017A
```

O `CheckpointManager` identificou corretamente que o checkpoint estava fora da janela disponível:

```python
if from_lsn < min_lsn:
    raise RuntimeError(
        "JANELA CDC PERDIDA: o checkpoint está "
        "fora da retenção disponível."
    )
```

Esse comportamento foi mantido. Não foi removida a proteção contra perda silenciosa de dados.

### 5.1. Estratégia adotada

Foi decidido excluir somente o registro do checkpoint da instância `dbo_PZ_PET`.

Com isso, a próxima execução do coletor utiliza o LSN mínimo disponível e o LSN máximo atual.

O método já existente em `CheckpointManager` trata essa situação:

```python
if last_checkpoint is None:
    return min_lsn, max_lsn
```

### 5.2. Parar a aplicação

Antes da alteração, a aplicação foi interrompida com:

```text
Ctrl + C
```

Isso evita concorrência entre a aplicação e o procedimento de manutenção do DuckDB.

### 5.3. Excluir somente o checkpoint antigo

Foi executado no PowerShell:

```powershell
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
```

**Importante:** não foram removidos registros de `cdc_events`, `process_samples` ou das tabelas analíticas.

A exclusão foi restrita à tabela `acquisition_checkpoint`.

---

## 6. Retomada da aquisição incremental

Após a reinicialização do checkpoint, a aplicação foi iniciada novamente:

```powershell
python app.py
```

O coletor identificou a ausência de checkpoint e iniciou a leitura a partir do novo limite mínimo CDC.

### 6.1. Primeira aquisição

Resultado registrado:

```text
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
```

A primeira aquisição recuperou 389 eventos disponíveis no novo intervalo.

### 6.2. Segunda aquisição

```text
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
```

### 6.3. Terceira aquisição

```text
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
```

### 6.4. Resumo da recuperação

| Indicador | Resultado |
|---|---:|
| Eventos da primeira aquisição | 389 |
| Eventos da segunda aquisição | 60 |
| Eventos da terceira aquisição | 60 |
| Total lido | 509 |
| Total inserido | 509 |
| Duplicados | 0 |
| Falhas de aquisição | 0 |
| Status | Sucesso |

A aplicação voltou a executar a aquisição incremental com intervalo aproximado de 60 segundos.

O checkpoint é atualizado somente depois que a leitura completa do intervalo termina e a transação DuckDB é confirmada.

**Conclusão:** aquisição CDC restabelecida, com avanço contínuo dos LSNs e sem duplicações nos ciclos apresentados.

---

## 7. Próxima etapa: incorporar a nova coluna ao banco analítico

A coluna `ADM_PROD_ENCHEDORA` já está presente na captura CDC, mas ainda é necessário garantir sua disponibilidade nas camadas de processamento e análise.

A inclusão deve ser feita de forma incremental, preservando o histórico existente.

### 7.1. Arquitetura de processamento

O fluxo esperado será:

```text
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
```

### 7.2. Etapa 1 — confirmar a coluna no payload CDC

Antes de alterar o processamento, verificar se os novos eventos possuem os dois campos:

```text
ADM_PROD_ENCHEDORA
ADM_PROD_ENCHEDORA_Quality
```

A consulta deve examinar o JSON armazenado em `cdc_events`.

Exemplo de verificação:

```sql
SELECT
    event_key,
    payload
FROM cdc_events
ORDER BY received_at DESC
LIMIT 10;
```

Confirmar:

- Se `ADM_PROD_ENCHEDORA` está presente.
- Se `ADM_PROD_ENCHEDORA_Quality` está presente.
- Se os valores são recebidos corretamente.
- Se existem valores nulos.
- Se os tipos recebidos são compatíveis com a conversão esperada.

A coluna de origem foi identificada como `INT NULL`. A coluna de qualidade também deve ter seu tipo confirmado antes de definir a conversão definitiva.

### 7.3. Etapa 2 — atualizar o catálogo de sinais

Arquivo envolvido:

```text
processing/signal_mapping.py
```

Incluir os novos sinais no catálogo:

| Sinal | Descrição | Tipo esperado |
|---|---|---|
| ADM_PROD_ENCHEDORA | Admissão de produto na enchedora | INT |
| ADM_PROD_ENCHEDORA_Quality | Qualidade do sinal de admissão | Confirmar na origem |

A qualidade do sinal deve ser tratada separadamente do valor do processo.

Não interpretar um valor nulo ou um sinal inválido como confirmação de válvula fechada ou ausência de admissão.

### 7.4. Etapa 3 — atualizar a estrutura de process_samples

Arquivo envolvido:

```text
processing/process_samples.py
```

A tabela `process_samples` deverá receber as novas colunas.

Antes de alterar, verificar o esquema atual:

```sql
DESCRIBE process_samples;
```

Se os campos ainda não existirem, incluir por meio de migração compatível:

```sql
ALTER TABLE process_samples
ADD COLUMN ADM_PROD_ENCHEDORA INTEGER;

ALTER TABLE process_samples
ADD COLUMN ADM_PROD_ENCHEDORA_Quality INTEGER;
```

O tipo da coluna de qualidade deve ser ajustado conforme a definição efetiva da origem.

A migração deve ser idempotente: verificar se a coluna já existe antes de executar o `ALTER TABLE`.

**Não recriar a tabela `process_samples` e não apagar as amostras existentes.**

### 7.5. Etapa 4 — atualizar a extração do JSON

No processamento dos eventos CDC, incluir a extração dos novos campos.

Exemplo conceitual:

```sql
TRY_CAST(
    json_extract_string(
        payload,
        '$.ADM_PROD_ENCHEDORA'
    ) AS INTEGER
) AS ADM_PROD_ENCHEDORA
```

E, após confirmar o tipo de origem:

```sql
TRY_CAST(
    json_extract_string(
        payload,
        '$.ADM_PROD_ENCHEDORA_Quality'
    ) AS INTEGER
) AS ADM_PROD_ENCHEDORA_Quality
```

A extração deverá seguir o padrão já utilizado para as demais tags.

Manter:

- Conversão segura com `TRY_CAST`.
- Tratamento de valores nulos.
- Identificação da qualidade do sinal.
- Idempotência pelo `event_key`.
- Transação DuckDB.
- Separação entre aquisição e processamento analítico.

### 7.6. Etapa 5 — validar a nova coluna

Após atualizar o processamento, executar uma validação de consistência.

Exemplo:

```sql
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
```

Também verificar a distribuição dos valores:

```sql
SELECT
    ADM_PROD_ENCHEDORA,
    ADM_PROD_ENCHEDORA_Quality,
    COUNT(*) AS quantidade
FROM process_samples
GROUP BY
    ADM_PROD_ENCHEDORA,
    ADM_PROD_ENCHEDORA_Quality
ORDER BY quantidade DESC;
```

A validação deverá confirmar que:

- Os valores são convertidos corretamente.
- A qualidade é preservada.
- Não houve perda de amostras anteriores.
- A inclusão não gerou duplicações.
- Os valores nulos são tratados adequadamente.

### 7.7. Etapa 6 — validar a semântica operacional

A coluna `ADM_PROD_ENCHEDORA` deve ser investigada antes de ser utilizada como regra definitiva de segmentação.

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

---

## 8. Próximas etapas do projeto

A sequência recomendada para continuar o desenvolvimento é:

| Ordem | Atividade | Objetivo |
|---|---|---|
| 1 | Confirmar os campos no payload CDC | Garantir a captura da nova coluna |
| 2 | Atualizar `signal_mapping.py` | Registrar os novos sinais |
| 3 | Migrar `process_samples` | Disponibilizar as colunas no DuckDB |
| 4 | Atualizar `process_samples.py` | Extrair os novos valores do JSON |
| 5 | Validar conversões e qualidade | Garantir consistência dos dados |
| 6 | Atualizar consultas analíticas | Tornar os sinais disponíveis para os estudos |
| 7 | Investigar a semântica do sinal | Definir sua utilização operacional |
| 8 | Atualizar regras de segmentação | Melhorar a inferência de estados |

### 8.1. Objetivo analítico seguinte

A inclusão do sinal permitirá evoluir a segmentação operacional do pasteurizador.

O objetivo é diferenciar:

- Produção efetiva para a enchedora.
- Retorno de produto para o tanque de equilíbrio.
- Circulação ou operação com água.
- Transições entre estados.
- Condições indeterminadas.

A inferência deve combinar sinais físicos e lógicos, sem tratar `STEP_NO_UHT` ou `ADM_PROD_ENCHEDORA` isoladamente como prova do estado físico do equipamento.

---

## 9. Cuidados operacionais

1. Não desabilitar o CDC sem necessidade.
2. Não excluir a tabela `cdc_events` para reiniciar a aquisição.
3. Não excluir `process_samples` para incluir novas colunas.
4. Não atualizar o checkpoint manualmente sem validar os limites LSN.
5. Não avançar o checkpoint antes da conclusão da leitura e da gravação.
6. Não alterar a tabela original do supervisório para atender ao processamento analítico.
7. Manter a retenção CDC compatível com o período máximo em que a aplicação pode ficar desligada.
8. Monitorar `sys.dm_cdc_log_scan_sessions` e `sys.dm_cdc_errors`.
9. Validar a qualidade dos sinais antes de utilizá-los nas regras analíticas.
10. Manter a aquisição independente das análises, permitindo que novas funcionalidades sejam desenvolvidas sem alterar o coletor CDC.

---

## 10. Estado atual do projeto

| Componente | Situação |
|---|---|
| SQL Server | Operacional |
| CDC no banco | Habilitado |
| CDC em `dbo.PZ_PET` | Habilitado |
| Nova coluna na captura | Capturada na estrutura de 203 colunas |
| Job de captura | Executando normalmente |
| Erros CDC após reinicialização | Nenhum registrado na validação |
| Checkpoint antigo | Removido |
| Novo checkpoint | Atualizado pela aplicação após aquisição |
| `cdc_events` | Preservada |
| `process_samples` | Preservada |
| DuckDB | Mantido |
| Aquisição incremental | Restabelecida |
| Inclusão da nova coluna no banco analítico | Pendente |
| Validação semântica do sinal | Pendente |

**Conclusão geral:** a recuperação do CDC foi concluída com sucesso em 02/12/2026. A aquisição incremental voltou a operar com o novo LSN inicial, preservando os dados históricos do DuckDB. O próximo trabalho deve se concentrar exclusivamente na evolução do processamento e do esquema analítico para incorporar `ADM_PROD_ENCHEDORA` e seu respectivo sinal de qualidade.