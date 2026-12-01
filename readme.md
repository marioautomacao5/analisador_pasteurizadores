# Pasteurização Analytics

**Plataforma de aquisição incremental e análise de dados de
pasteurizadores industriais.**

Projeto desenvolvido em Python para coletar, armazenar e preparar dados
históricos e operacionais de pasteurizadores, utilizando SQL Server CDC
(*Change Data Capture*) como mecanismo de captura incremental e DuckDB
como banco analítico local.

O objetivo inicial é implementar uma prova de conceito no pasteurizador
PET, validar a confiabilidade da aquisição e estabelecer uma arquitetura
que possa ser expandida posteriormente para outros pasteurizadores e
unidades industriais.

------------------------------------------------------------------------

## 1. Objetivos do projeto

O projeto busca construir uma infraestrutura de dados para análise do
comportamento operacional dos pasteurizadores.

Principais objetivos:

-   Capturar alterações realizadas nas tabelas de instrumentação do
    Elipse E3.
-   Implementar aquisição incremental utilizando SQL Server CDC.
-   Evitar consultas recorrentes e varreduras completas na tabela
    operacional.
-   Persistir os eventos capturados em um banco analítico local.
-   Garantir continuidade da aquisição após falhas de conexão ou
    reinicializações.
-   Controlar checkpoints para evitar perda de dados durante a coleta.
-   Preparar os dados para análises de processo, indicadores e
    dashboards.
-   Permitir a expansão da solução para outros equipamentos e
    pasteurizadores.

### Aplicações futuras

A base analítica poderá suportar:

-   Análise histórica de temperaturas e variáveis de processo.
-   Avaliação de ciclos de pasteurização.
-   Identificação de desvios operacionais.
-   Análise de transições entre etapas do processo.
-   Monitoramento de estabilidade térmica.
-   Comparação entre ciclos de produção.
-   Identificação de comportamentos anormais.
-   Construção de indicadores de desempenho operacional.

------------------------------------------------------------------------

## 2. Arquitetura

A arquitetura utiliza três componentes principais:

1.  **SQL Server:** banco operacional que recebe os dados do sistema
    supervisório Elipse E3.
2.  **Python:** responsável pela comunicação com o SQL Server, leitura
    dos eventos CDC, controle de checkpoints e tratamento dos dados.
3.  **DuckDB:** banco analítico local responsável pela persistência dos
    eventos capturados.

### Fluxo de aquisição

``` text
                 SISTEMA SUPERVISÓRIO
                       ELIPSE E3
                          |
                          v
                    SQL SERVER
                 BD_Instrumentos_PZ_PET
                          |
                          v
                     SQL SERVER CDC
                 Change Data Capture
                          |
                          v
                  PYTHON - AQUISIÇÃO
                          |
              +-----------+-----------+
              |                       |
              v                       v
        Leitura incremental      Controle LSN
              |                       |
              +-----------+-----------+
                          |
                          v
                  PERSISTÊNCIA LOCAL
                       DUCKDB
                          |
                          v
                 BASE ANALÍTICA
                          |
                          v
              ANÁLISES E DASHBOARDS
```

### Princípio de funcionamento

O SQL Server CDC registra as alterações realizadas na tabela monitorada.

A aplicação Python consulta os eventos disponíveis dentro de um
intervalo de LSN (*Log Sequence Number*), transfere os registros em
lotes e os persiste no DuckDB.

Após a conclusão da leitura e gravação de todo o intervalo, o checkpoint
correspondente é atualizado na mesma transação do DuckDB.

Esse mecanismo permite retomar a aquisição a partir do último intervalo
confirmado.

------------------------------------------------------------------------

## 3. Tecnologias utilizadas

  Tecnologia       Aplicação
  ---------------- -------------------------------------
  Python 3.14      Desenvolvimento da aplicação
  SQL Server       Banco operacional
  SQL Server CDC   Captura incremental de alterações
  pyodbc           Comunicação com SQL Server
  DuckDB           Banco analítico local
  python-dotenv    Gerenciamento de configurações
  Logging          Registro operacional e diagnóstico
  PowerShell       Execução e administração no Windows
  Git / GitHub     Versionamento do código

------------------------------------------------------------------------

## 4. Ambiente de desenvolvimento

Ambiente inicial da prova de conceito:

  Parâmetro                         Configuração
  --------------------------------- -------------------------------
  Sistema operacional               Windows
  Linguagem                         Python 3.14.10
  Arquitetura                       64 bits
  Banco operacional                 SQL Server
  Driver ODBC                       ODBC Driver 18 for SQL Server
  Banco analítico                   DuckDB
  Comunicação                       TCP/IP
  Intervalo de aquisição desejado   60 segundos
  Tamanho do lote                   1.000 registros
  Timeout de consulta               30 segundos
  Retenção CDC configurada          7 dias

Os parâmetros acima representam a configuração inicial da prova de
conceito, não requisitos definitivos de produção.

------------------------------------------------------------------------

## 5. Estrutura do projeto

``` text
analisador_pasteurizadores/
│
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
├── app.py
│
├── config/
│   ├── __init__.py
│   └── settings.py
│
├── database/
│   ├── __init__.py
│   ├── sqlserver_reader.py
│   └── duckdb_writer.py
│
├── acquisition/
│   ├── __init__.py
│   ├── incremental_reader.py
│   └── checkpoint.py
│
├── analytics/
│
├── data/
│   └── analytics.duckdb
│
└── logs/
    └── acquisition.log
```

### Responsabilidade dos módulos

#### `app.py`

Ponto de entrada da aplicação.

Responsabilidades:

-   Validar configurações.
-   Inicializar os logs.
-   Instanciar o mecanismo de aquisição.
-   Executar o ciclo contínuo de coleta.
-   Controlar o intervalo entre ciclos.
-   Tratar exceções e encerramento da aplicação.

#### `config/settings.py`

Centraliza as configurações do projeto.

Responsabilidades:

-   Carregar variáveis do arquivo `.env`.
-   Definir parâmetros de conexão.
-   Definir o caminho do DuckDB.
-   Configurar tamanho dos lotes.
-   Configurar intervalo de aquisição.
-   Validar os parâmetros obrigatórios.

#### `database/sqlserver_reader.py`

Implementa a comunicação com o SQL Server.

Responsabilidades:

-   Abrir conexões utilizando pyodbc.
-   Consultar os limites disponíveis do CDC.
-   Consultar e incrementar LSNs.
-   Executar a função de leitura incremental.
-   Retornar os registros em lotes.

#### `database/duckdb_writer.py`

Implementa a persistência local.

Responsabilidades:

-   Criar e inicializar as tabelas analíticas.
-   Persistir os eventos CDC.
-   Gerenciar transações.
-   Consultar e atualizar checkpoints.
-   Controlar a integridade da gravação.
-   Disponibilizar informações de status da base.

#### `acquisition/checkpoint.py`

Gerencia a continuidade da aquisição.

Responsabilidades:

-   Identificar o último LSN confirmado.
-   Calcular o próximo intervalo de leitura.
-   Validar os limites de retenção CDC.
-   Impedir avanço indevido do checkpoint.
-   Interromper a aquisição quando houver risco de perda de dados.

#### `acquisition/incremental_reader.py`

Coordena o processo de aquisição.

Responsabilidades:

-   Consultar os limites CDC.
-   Recuperar o checkpoint local.
-   Calcular o intervalo de leitura.
-   Solicitar os eventos ao SQL Server.
-   Persistir os lotes no DuckDB.
-   Confirmar o checkpoint somente após a conclusão da janela.

#### `analytics/`

Será responsável pelas rotinas de análise dos dados, preparação de
indicadores e consultas analíticas.

------------------------------------------------------------------------

## 6. Configuração do ambiente

### 6.1. Clonar o repositório

``` powershell
git clone URL_DO_REPOSITORIO
cd analisador_pasteurizadores
```

### 6.2. Criar ambiente virtual

``` powershell
python -m venv .venv
```

Ativar o ambiente:

``` powershell
.\.venv\Scripts\Activate.ps1
```

### 6.3. Instalar dependências

``` powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 6.4. Configurar variáveis de ambiente

Criar o arquivo `.env` a partir do modelo:

``` powershell
Copy-Item .env.example .env
```

Exemplo de configuração:

``` dotenv
# SQL SERVER
SQL_SERVER=192.168.1.230,52926
SQL_DATABASE=BD_Instrumentos_PZ_PET
SQL_USER=SEU_USUARIO
SQL_PASSWORD=SUA_SENHA
SQL_DRIVER=ODBC Driver 18 for SQL Server
SQL_TIMEOUT=30

# CDC
CDC_CAPTURE_INSTANCE=dbo_PZ_PET
CDC_RETENTION_MINUTES=10080

# DUCKDB
DUCKDB_PATH=data/analytics.duckdb

# AQUISIÇÃO
ACQUISITION_INTERVAL=60
BATCH_SIZE=1000

# LOGS
LOG_LEVEL=INFO
LOG_PATH=logs/acquisition.log
```

**Segurança:** o arquivo `.env` contém credenciais e não deve ser
enviado ao GitHub. O repositório deve conter apenas `.env.example`, sem
senhas ou informações confidenciais.

### 6.5. Driver ODBC

É necessário ter instalado o Microsoft ODBC Driver 18 for SQL Server,
compatível com a arquitetura do Python utilizado.

A conexão inicial utiliza:

-   TCP/IP.
-   Criptografia habilitada.
-   `TrustServerCertificate=yes` na configuração provisória da prova de
    conceito.

Em ambiente definitivo, recomenda-se configurar certificados confiáveis
e revisar essa opção conforme a política de segurança da infraestrutura.

------------------------------------------------------------------------

## 7. Banco operacional e configuração CDC

### Banco de dados

``` text
Servidor: SQL Server
Banco: BD_Instrumentos_PZ_PET
Tabela: dbo.PZ_PET
Capture instance: dbo_PZ_PET
```

A tabela `dbo.PZ_PET` recebe os registros de instrumentação do
pasteurizador PET por meio do sistema supervisório.

Características observadas:

-   Aproximadamente 31 milhões de registros no levantamento inicial.
-   Frequência de aquisição próxima de um registro por segundo.
-   Tabela sem chave primária.
-   Estrutura originalmente utilizada pelo sistema supervisório.

### Configuração CDC

O CDC foi habilitado no banco e na tabela monitorada.

Configurações da prova de conceito:

  Parâmetro           Configuração
  ------------------- ------------------------
  Banco monitorado    BD_Instrumentos_PZ_PET
  Tabela monitorada   dbo.PZ_PET
  Capture instance    dbo_PZ_PET
  Net changes         Desabilitado
  Retenção            10.080 minutos
  Capture job         Habilitado
  Cleanup job         Habilitado

O CDC utiliza os mecanismos nativos do SQL Server para capturar as
alterações registradas no log de transações.

O processo de aquisição Python não precisa consultar continuamente os
milhões de registros da tabela original.

### Permissões

O usuário utilizado pela aplicação deve possuir apenas as permissões
necessárias:

-   Acesso ao banco monitorado.
-   Permissão de leitura na tabela original, quando necessária.
-   Acesso à função CDC da capture instance.
-   Permissão de leitura dos metadados necessários à aquisição.

Não é necessário conceder `sysadmin`, `db_owner` ou permissões
administrativas amplas ao usuário da aplicação.

------------------------------------------------------------------------

## 8. Estratégia de aquisição incremental

A aquisição utiliza LSN como referência de continuidade.

O campo `E3TimeStamp` representa o horário associado ao registro de
instrumentação, mas não é utilizado como mecanismo de checkpoint.

### Funcionamento

1.  Consultar o menor LSN disponível no CDC.
2.  Consultar o maior LSN capturado.
3.  Recuperar o último checkpoint armazenado no DuckDB.
4.  Determinar o próximo intervalo.
5.  Consultar os eventos CDC disponíveis.
6.  Ler os registros em lotes.
7.  Persistir os eventos no DuckDB.
8.  Atualizar o checkpoint.
9.  Confirmar a transação.

### Função de leitura

A leitura utiliza a função:

``` sql
cdc.fn_cdc_get_all_changes_dbo_PZ_PET
```

Exemplo conceitual:

``` sql
SELECT *
FROM cdc.fn_cdc_get_all_changes_dbo_PZ_PET(
    @from_lsn,
    @to_lsn,
    'all'
);
```

O parâmetro `'all'` permite preservar as operações de alteração
disponibilizadas pela função CDC.

### Operações CDC

  Operação   Significado
  ---------- ---------------------------------
  1          Exclusão
  2          Inserção
  3          Imagem anterior de atualização
  4          Imagem posterior de atualização

As operações são armazenadas separadamente para permitir reconstrução e
interpretação posterior das alterações.

### Leitura em lotes

A aplicação utiliza `fetchmany()` para limitar a quantidade de registros
mantidos em memória simultaneamente.

O tamanho inicial configurado é de 1.000 registros.

**Importante:** o tamanho do lote não determina o intervalo de
checkpoint.

O checkpoint somente pode avançar depois que todo o intervalo LSN
selecionado tiver sido processado e persistido com sucesso.

------------------------------------------------------------------------

## 9. Persistência no DuckDB

O banco analítico local é:

``` text
data/analytics.duckdb
```

Na implementação inicial, são utilizadas duas tabelas principais.

### `cdc_events`

Armazena os eventos capturados.

  Campo         Descrição
  ------------- -----------------------------------------
  event_key     Identificador de idempotência do evento
  start_lsn     LSN da transação
  seqval        Sequência da alteração
  operation     Tipo de operação CDC
  update_mask   Máscara de colunas atualizadas
  payload       Dados originais do evento em JSON
  received_at   Horário de persistência local

Os dados de instrumentação são armazenados no campo `payload`,
preservando as colunas capturadas pelo CDC.

### `acquisition_checkpoint`

Armazena o último intervalo confirmado.

  Campo              Descrição
  ------------------ ------------------------------
  capture_instance   Identificação da captura CDC
  last_lsn           Último LSN confirmado
  updated_at         Horário da atualização

### Consistência transacional

A gravação dos eventos e a atualização do checkpoint são realizadas na
mesma transação DuckDB.

Isso evita que o checkpoint seja confirmado sem que os respectivos
eventos tenham sido persistidos.

Se ocorrer uma falha antes do `COMMIT`, a transação deve ser revertida.

A aplicação utiliza essa propriedade para garantir retomada a partir do
último intervalo confirmado.

------------------------------------------------------------------------

## 10. Recuperação após interrupções

A aplicação foi projetada considerando que a máquina de engenharia pode
perder conexão com o SQL Server, ser desligada ou reiniciada.

### Interrupção entre ciclos

Ao reiniciar:

1.  A aplicação recupera o checkpoint salvo no DuckDB.
2.  Consulta os limites CDC atuais.
3.  Calcula o próximo LSN.
4.  Continua a aquisição a partir do ponto confirmado.

### Interrupção durante a gravação

Se a aplicação falhar antes da confirmação da transação:

-   Os eventos da transação incompleta não devem ser considerados
    confirmados.
-   O checkpoint permanece no último valor confirmado.
-   A aplicação poderá reler o intervalo na próxima execução.

### Perda da janela de retenção

O CDC possui uma política de limpeza dos eventos antigos.

Na configuração inicial, a retenção é de sete dias.

Se a aplicação permanecer desligada por tempo suficiente para que o SQL
Server elimine eventos ainda não coletados, o checkpoint poderá ficar
fora da janela disponível.

Nesse caso, a aplicação deve interromper a aquisição e gerar um erro
explícito.

**Não avançar automaticamente o checkpoint para o menor LSN
disponível.**

Isso poderia causar perda silenciosa de dados.

A recuperação após perda da janela deverá ser tratada como procedimento
operacional específico, com avaliação dos dados ausentes e definição de
uma estratégia de recomposição.

------------------------------------------------------------------------

## 11. Monitoramento operacional

A aplicação utiliza o módulo `logging` do Python para registrar o
comportamento da aquisição.

Arquivo padrão:

``` text
logs/acquisition.log
```

O monitoramento deverá acompanhar:

-   Horário de início e término dos ciclos.
-   Duração da aquisição.
-   Quantidade de eventos lidos.
-   Quantidade de eventos efetivamente inseridos.
-   Quantidade de duplicidades.
-   Quantidade de lotes processados.
-   Taxa de leitura em registros por segundo.
-   Taxa de persistência.
-   LSN inicial e final de cada intervalo.
-   Checkpoint confirmado.
-   Erros de conexão.
-   Falhas de persistência.
-   Situações de perda da janela CDC.

### Indicadores principais

**Taxa de leitura:**

``` text
eventos_lidos / duração_da_aquisição
```

**Taxa de persistência:**

``` text
eventos_inseridos / duração_da_aquisição
```

**Duplicidades:**

``` text
eventos_lidos - eventos_inseridos
```

**Atraso de captura CDC:**

Pode ser estimado comparando o horário da última transação capturada com
o horário atual do servidor SQL Server.

Esse indicador representa o atraso do mecanismo CDC, não necessariamente
o atraso total da aplicação.

### Primeiro ciclo real

O primeiro ciclo poderá processar um volume significativamente maior do
que os ciclos seguintes.

Isso ocorre porque a aplicação começa a partir do menor LSN ainda
disponível na retenção CDC quando não existe checkpoint local.

O volume inicial dependerá do período transcorrido desde o início da
captura e da limpeza dos eventos antigos.

Durante esse processo, é importante acompanhar o progresso por lote e a
taxa de persistência.

------------------------------------------------------------------------

## 12. Limitações e cuidados conhecidos

### Ausência de chave primária na tabela original

A tabela `dbo.PZ_PET` não possui chave primária.

Por isso, a configuração CDC utiliza:

``` text
supports_net_changes = 0
```

A aplicação trabalha com os eventos individuais de alteração, sem
depender da funcionalidade de consolidação de alterações por chave.

### Identificação única dos eventos

A implementação inicial utiliza uma chave derivada de metadados CDC,
baseada em:

-   `__$start_lsn`
-   `__$seqval`
-   `__$operation`

Essa combinação deve ser validada quanto à unicidade antes de ser
considerada uma garantia definitiva de identificação dos eventos.

A função CDC utilizada não expõe `__$command_id`, embora essa coluna
exista na tabela física de alterações CDC.

Portanto, a estratégia de idempotência deverá ser validada considerando
a possibilidade de eventos distintos compartilharem os mesmos metadados
utilizados na chave.

Não se deve assumir que a deduplicação atual comprova, por si só, a
ausência de perda de eventos.

### Retenção CDC

A retenção de sete dias é uma janela operacional, não uma garantia de
recuperação ilimitada.

O tempo máximo de indisponibilidade tolerável depende da capacidade de
recuperação e do volume de eventos acumulados.

### Banco local

O DuckDB é utilizado inicialmente como armazenamento analítico local.

O arquivo não deve ser sincronizado simultaneamente por múltiplos
processos de escrita independentes.

A estratégia de implantação definitiva deverá considerar
disponibilidade, backup e proteção do arquivo local.

### Máquina de engenharia

A máquina de engenharia é utilizada como ambiente temporário de prova de
conceito.

Ela não deve ser considerada o ambiente definitivo de produção.

Após a validação, a aplicação deverá ser transferida para uma máquina ou
servidor apropriado, com disponibilidade e conectividade compatíveis com
a operação industrial.

------------------------------------------------------------------------

## 13. Execução da aplicação

Com o ambiente virtual ativado e o arquivo `.env` configurado:

``` powershell
python app.py
```

Para interromper a aplicação normalmente:

``` text
CTRL + C
```

A aplicação deverá encerrar suas conexões e liberar os recursos
utilizados.

Os registros operacionais estarão disponíveis em:

``` text
logs/acquisition.log
```

A base analítica estará disponível em:

``` text
data/analytics.duckdb
```

------------------------------------------------------------------------

## 14. Roadmap de desenvolvimento

O desenvolvimento será dividido em etapas para permitir validação
progressiva da arquitetura.

### Fase 1 --- Infraestrutura de aquisição

-   [x] Configurar ambiente Python.
-   [x] Validar conexão com SQL Server.
-   [x] Configurar acesso ao banco operacional.
-   [x] Habilitar SQL Server CDC.
-   [x] Configurar permissões específicas para o usuário Python.
-   [x] Criar estrutura modular do projeto.
-   [x] Inicializar banco DuckDB.
-   [x] Criar estrutura de armazenamento dos eventos.
-   [x] Criar estrutura de checkpoints.
-   [x] Implementar aquisição incremental por intervalos LSN.
-   [x] Implementar leitura em lotes.
-   [x] Implementar persistência transacional dos eventos e do
    checkpoint.
-   [x] Consolidar a execução contínua do coletor.
-   [x] Validar a carga inicial e os ciclos incrementais.

### Fase 2 --- Confiabilidade e observabilidade

-   [x] Implementar logs por ciclo e por lote.
-   [x] Medir separadamente preparação dos dados e gravação no DuckDB.
-   [x] Registrar quantidade de eventos lidos e inseridos.
-   [x] Registrar duração total e taxa de processamento.
-   [x] Verificar persistência do checkpoint após encerramento normal.
-   [x] Validar retomada após interrupção controlada entre ciclos.
-   [ ] Validar recuperação após interrupção abrupta durante a
    aquisição.
-   [ ] Validar definitivamente a estratégia de idempotência e unicidade
    dos eventos.
-   [ ] Medir atraso efetivo de captura CDC.
-   [ ] Implementar alertas operacionais para perda da janela CDC.
-   [ ] Definir e testar rotina de backup da base analítica.

### Fase 3 --- Camada analítica

-   [ ] Inspecionar a estrutura real da tabela `cdc_events`.
-   [ ] Validar operações CDC, intervalo temporal e frequência de
    amostragem.
-   [ ] Avaliar lacunas, duplicidades e valores nulos.
-   [ ] Definir o modelo analítico dos dados de instrumentação.
-   [ ] Implementar tratamento de qualidade dos dados.
-   [ ] Criar consultas para análise dos ciclos.
-   [ ] Estruturar a identificação das etapas de pasteurização.
-   [ ] Desenvolver indicadores operacionais.
-   [ ] Preparar dados para dashboards.

### Fase 4 --- Expansão

-   [ ] Incorporar outros pasteurizadores.
-   [ ] Generalizar a configuração por equipamento.
-   [ ] Implementar gerenciamento de múltiplas capture instances.
-   [ ] Avaliar implantação em servidor de automação.
-   [ ] Definir estratégia de operação contínua e manutenção.

------------------------------------------------------------------------

## 15. Diretrizes de desenvolvimento

Para manter a confiabilidade do projeto, algumas diretrizes devem ser
respeitadas:

1.  Não utilizar `E3TimeStamp` como substituto do checkpoint LSN.
2.  Não avançar o checkpoint antes da persistência completa do
    intervalo.
3.  Não ignorar erros de leitura ou gravação.
4.  Não descartar eventos CDC sem uma estratégia de integridade
    validada.
5.  Não executar varreduras completas recorrentes na tabela operacional.
6.  Não conceder privilégios administrativos desnecessários ao usuário
    Python.
7.  Não versionar credenciais, bancos locais ou logs.
8.  Não considerar a aplicação pronta para produção antes de validar
    recuperação, continuidade e integridade da aquisição.
9.  Manter a lógica de conexão, aquisição, persistência e análise em
    módulos separados.
10. Preservar os dados brutos capturados para permitir análises
    posteriores.

------------------------------------------------------------------------

## 16. Segurança e versionamento

Arquivos que devem ser versionados:

-   Código Python.
-   Configurações de exemplo.
-   Arquivos `requirements.txt`.
-   Documentação.
-   Scripts de implantação e manutenção.

Arquivos que não devem ser versionados:

-   `.env`.
-   Arquivos DuckDB.
-   Logs.
-   Ambientes virtuais.
-   Cache Python.
-   Arquivos temporários.

O `.gitignore` do projeto contempla essas exclusões.

------------------------------------------------------------------------

## 17. Estado atual do projeto

A primeira versão funcional da infraestrutura de aquisição incremental
para o pasteurizador PET foi concluída e validada em ambiente de prova
de conceito.

### Validações realizadas

-   Conexão Python com SQL Server e leitura da função CDC.
-   Carga inicial de 145.119 eventos, processados em 146 lotes.
-   Persistência dos eventos e do checkpoint no DuckDB.
-   Execução de ciclos incrementais contínuos após a carga inicial.
-   Reinicialização da aplicação com recuperação do checkpoint
    persistido.
-   Recuperação de 286 eventos acumulados durante uma parada controlada
    de aproximadamente três minutos.
-   Continuidade da aquisição após a recuperação, com ciclos
    subsequentes de aproximadamente 60 eventos por minuto.
-   Medição independente do tempo de preparação dos dados e da gravação
    no DuckDB.

### Referência de desempenho observada

Na carga inicial validada:

  Métrica                               Resultado
  -------------------------- --------------------
  Eventos lidos                           145.119
  Eventos inseridos                       145.119
  Lotes processados                           146
  Tempo de preparação                    10,584 s
  Tempo de gravação                       4,909 s
  Tempo total do intervalo               22,995 s
  Taxa média registrada        6.310,82 eventos/s

Após a carga inicial, os ciclos incrementais observados processaram
cerca de 60 eventos por minuto, com tempos de processamento muito
inferiores ao intervalo configurado de 60 segundos.

Em uma consulta posterior ao encerramento, a base continha 145.360
eventos. Após a parada controlada, a aplicação retomou a partir do LSN
seguinte ao checkpoint e inseriu os 286 eventos acumulados, sem
duplicidades detectadas nos lotes observados.

Esses resultados comprovam a carga inicial, a persistência transacional
e a retomada após uma interrupção controlada entre ciclos. Ainda não
comprovam recuperação após falha abrupta durante a aquisição nem
unicidade definitiva da chave de idempotência.

### Próxima etapa

A aquisição permanece separada da camada analítica. O próximo trabalho
será inspecionar a estrutura real dos eventos armazenados no DuckDB e
avaliar:

-   Colunas e tipos disponíveis.
-   Distribuição das operações CDC.
-   Intervalo temporal dos registros.
-   Frequência de amostragem e possíveis lacunas.
-   Valores nulos e qualidade dos sinais.

A prioridade passa a ser preparar e validar os dados para análise dos
ciclos de pasteurização, sem alterar a infraestrutura de aquisição já
validada.

------------------------------------------------------------------------

## 18. Visão de longo prazo

O Pasteurização Analytics pretende evoluir de uma ferramenta de
aquisição de dados para uma plataforma de análise de processos
industriais.

A primeira versão estabelece a base de aquisição incremental e
persistência local para o pasteurizador PET. A evolução seguirá em
etapas: primeiro validar a qualidade e a organização dos dados
capturados; depois desenvolver análises de ciclos, indicadores e
dashboards; por fim, expandir a arquitetura para outros pasteurizadores
e unidades industriais.

**Princípio central do projeto: primeiro garantir a integridade e a
continuidade dos dados; depois construir inteligência analítica sobre
eles.**
