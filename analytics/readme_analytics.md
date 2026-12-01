# Analytics Engine — Pasteurização Analytics

## 1. Objetivo

O módulo `analytics` é o motor de análises do projeto Pasteurização Analytics.

Sua finalidade é permitir a construção de estudos independentes sobre o processo de pasteurização, reutilizando os sinais armazenados em `process_samples`.

O motor não deve conter regras específicas de um único estudo. As análises são configuradas por meio de condições, fórmulas, indicadores e definições de estudos.

Principais aplicações previstas:

- Segmentação de estados operacionais;
- Identificação e análise de ciclos;
- Rastreabilidade de eventos e lotes;
- Desempenho térmico;
- Estabilidade de processo;
- Eficiência operacional;
- Análise de equipamentos;
- Indicadores de produção e perdas.

## 2. Arquitetura

```text
SQL Server CDC
      |
      v
process_samples
      |
      v
signal_mapping
      |
      v
ANALYTICS ENGINE
      |
      +-- models.py
      +-- schema.py
      +-- repository.py
      +-- conditions.py
      +-- formulas.py
      +-- state_detection.py
      +-- capsules.py
      +-- indicators.py
      +-- agregations.py
      +-- batch_analysis.py
      |
      v
DuckDB
      |
      +-- condition_definitions
      +-- formula_definitions
      +-- indicator_definitions
      +-- study_definitions
      +-- study_runs
      +-- condition_intervals
      +-- capsules
      +-- indicator_values
      +-- study_results
```

### Responsabilidade dos módulos

| Módulo | Responsabilidade |
|---|---|
| `models.py` | Definir os objetos e contratos analíticos |
| `schema.py` | Criar as tabelas do motor |
| `repository.py` | Cadastrar e consultar definições |
| `conditions.py` | Avaliar condições booleanas |
| `formulas.py` | Construir e avaliar expressões matemáticas |
| `state_detection.py` | Detectar intervalos de estados |
| `capsules.py` | Agrupar intervalos em unidades de análise |
| `indicators.py` | Calcular e persistir indicadores |
| `agregations.py` | Consolidar resultados estatisticamente |
| `batch_analysis.py` | Orquestrar a execução integrada de estudos |

## 3. Banco de dados analítico

O motor utiliza o mesmo DuckDB da aplicação.

### Método `create_analytics_schema(conn)`

Localização: `analytics/schema.py`

Cria as tabelas necessárias para armazenar as definições e os resultados.

```python
import duckdb

from config.settings import DUCKDB_PATH
from analytics.schema import create_analytics_schema

conn = duckdb.connect(str(DUCKDB_PATH))

create_analytics_schema(conn)

conn.close()
```

### Tabelas

| Tabela | Finalidade |
|---|---|
| `condition_definitions` | Definições das condições |
| `formula_definitions` | Definições das fórmulas |
| `indicator_definitions` | Definições dos indicadores |
| `study_definitions` | Cadastro dos estudos |
| `study_runs` | Histórico de execuções |
| `condition_intervals` | Intervalos identificados pelas condições |
| `capsules` | Unidades de análise |
| `indicator_values` | Valores calculados dos indicadores |
| `study_results` | Resultados consolidados |

As definições representam a configuração dos estudos. As tabelas de execução armazenam os resultados produzidos.

## 4. Modelos — `models.py`

Define os objetos utilizados para representar os componentes de um estudo.

### `ConditionDefinition`

Representa uma condição lógica.

```python
ConditionDefinition(
    condition_id="TEMP_HIGH",
    name="Temperatura elevada",
    expression={
        "operator": "greater_than",
        "signal": "TT06",
        "value": 90
    },
    description="Identifica amostras com TT06 acima de 90."
)
```

### `FormulaDefinition`

Representa uma expressão matemática.

```python
FormulaDefinition(
    formula_id="TEMP_DIFF",
    name="Diferença de temperatura",
    expression={
        "operator": "subtract",
        "left": {"signal": "TT06"},
        "right": {"signal": "TT07"}
    },
    unit="°C"
)
```

### `IndicatorDefinition`

Define como uma fórmula será agregada.

```python
IndicatorDefinition(
    indicator_id="TEMP_DIFF_MEAN",
    name="Diferença térmica média",
    formula_id="TEMP_DIFF",
    aggregation="mean",
    unit="°C"
)
```

Agregações disponíveis no modelo:

- `mean`;
- `sum`;
- `min`;
- `max`;
- `count`;
- `first`;
- `last`;
- `std`;
- `duration`.

### `StudyDefinition`

Agrupa as definições necessárias para um estudo.

```python
StudyDefinition(
    study_id="THERMAL_STUDY",
    name="Estudo de desempenho térmico",
    condition_ids=["TEMP_HIGH"],
    formula_ids=["TEMP_DIFF"],
    indicator_ids=["TEMP_DIFF_MEAN"],
    config={}
)
```

## 5. Repositório — `repository.py`

Responsável por cadastrar, atualizar e consultar as definições.

Todos os métodos recebem uma conexão DuckDB.

### Condições

| Método | Função |
|---|---|
| `save_condition(conn, condition)` | Cadastra ou atualiza uma condição |
| `get_condition(conn, condition_id)` | Recupera uma condição |
| `list_conditions(conn, active_only=False)` | Lista condições |

### Fórmulas

| Método | Função |
|---|---|
| `save_formula(conn, formula)` | Cadastra ou atualiza uma fórmula |
| `get_formula(conn, formula_id)` | Recupera uma fórmula |
| `list_formulas(conn, active_only=False)` | Lista fórmulas |

### Indicadores

| Método | Função |
|---|---|
| `save_indicator(conn, indicator)` | Cadastra ou atualiza um indicador |
| `get_indicator(conn, indicator_id)` | Recupera um indicador |
| `list_indicators(conn, active_only=False)` | Lista indicadores |

### Estudos

| Método | Função |
|---|---|
| `save_study(conn, study)` | Cadastra ou atualiza um estudo |
| `get_study(conn, study_id)` | Recupera um estudo |
| `list_studies(conn, active_only=False)` | Lista estudos |

O repositório valida as referências entre os objetos. Um indicador, por exemplo, precisa referenciar uma fórmula existente.

## 6. Condições — `conditions.py`

### Método `evaluate_condition()`

Avalia uma condição sobre as amostras de `process_samples`.

```python
from analytics.conditions import evaluate_condition

result = evaluate_condition(
    conn=conn,
    condition_id="TEMP_HIGH",
    valid_only=True
)

print(result)
```

Parâmetros:

- `conn`: conexão DuckDB;
- `condition_id`: identificador da condição;
- `start_timestamp`: início opcional do período;
- `end_timestamp`: fim opcional do período;
- `valid_only`: considera somente amostras válidas;
- `sample_limit`: limite da prévia retornada.

O resultado apresenta quantidade total de amostras, correspondências, percentual de correspondência, timestamps e prévia dos registros.

### Operadores disponíveis

- `greater_than`;
- `greater_equal`;
- `less_than`;
- `less_equal`;
- `equal`;
- `not_equal`;
- `between`;
- `is_null`;
- `is_not_null`;
- `and`;
- `or`;
- `not`.

As condições utilizam sinais existentes no catálogo `signal_mapping` e disponíveis em `process_samples`.

## 7. Fórmulas — `formulas.py`

### Método `build_formula_sql()`

Carrega uma fórmula cadastrada e constrói a expressão SQL correspondente.

É utilizado internamente pelo método de avaliação.

### Método `evaluate_formula()`

Calcula uma fórmula sobre as amostras do processo.

```python
from analytics.formulas import evaluate_formula

result = evaluate_formula(
    conn=conn,
    formula_id="TEMP_DIFF",
    valid_only=True
)

print(result)
```

Parâmetros principais:

- `conn`;
- `formula_id`;
- `start_timestamp`;
- `end_timestamp`;
- `capsule_id`;
- `valid_only`;
- `sample_limit`.

O retorno apresenta estatísticas dos valores calculados, incluindo média, mínimo, máximo, quantidade de resultados e prévia.

### Operadores matemáticos

- `add`;
- `subtract`;
- `multiply`;
- `divide`;
- `abs`;
- `sqrt`;
- `power`;
- `round`;
- `min`;
- `max`.

As fórmulas são armazenadas em JSON. Isso permite criar expressões sem escrever uma consulta SQL específica para cada estudo.

## 8. Detecção de estados — `state_detection.py`

### Método `detect_state_intervals()`

Identifica intervalos contínuos em que uma condição permanece verdadeira.

```python
from analytics.state_detection import detect_state_intervals

result = detect_state_intervals(
    conn=conn,
    condition_id="TEMP_HIGH",
    run_id="RUN_001",
    max_gap_seconds=120
)

print(result)
```

Parâmetros:

- `conn`;
- `condition_id`;
- `run_id`;
- `start_timestamp`;
- `end_timestamp`;
- `valid_only`;
- `max_gap_seconds`.

O método:

1. Recupera a condição;
2. Consulta as amostras em ordem cronológica;
3. Avalia a expressão;
4. Identifica início e fim dos intervalos;
5. Trata transições para falso;
6. Fecha intervalos quando há lacunas excessivas de aquisição;
7. Persiste os resultados em `condition_intervals`.

O parâmetro `max_gap_seconds` define o intervalo máximo permitido entre amostras consecutivas.

## 9. Cápsulas — `capsules.py`

### Método `create_capsules_from_intervals()`

Agrupa intervalos em unidades de análise.

```python
from analytics.capsules import create_capsules_from_intervals

result = create_capsules_from_intervals(
    conn=conn,
    run_id="RUN_001",
    study_id="THERMAL_STUDY",
    condition_id="TEMP_HIGH",
    capsule_type="EVENTO_TEMPERATURA",
    merge_gap_seconds=30
)

print(result)
```

Parâmetros:

- `conn`;
- `run_id`;
- `study_id`;
- `condition_id`;
- `capsule_type`;
- `merge_gap_seconds`.

O método agrupa intervalos sobrepostos ou próximos, gera identificadores determinísticos e persiste as cápsulas.

Uma cápsula pode representar um evento, ciclo, lote ou período. Seu significado é definido pelo estudo.

## 10. Indicadores — `indicators.py`

### Método `evaluate_indicator()`

Calcula um indicador utilizando sua fórmula cadastrada.

```python
from analytics.indicators import evaluate_indicator

result = evaluate_indicator(
    conn=conn,
    indicator_id="TEMP_DIFF_MEAN",
    run_id="RUN_001",
    capsule_id="CAPSULE_001",
    persist=True
)

print(result)
```

Parâmetros:

- `conn`;
- `indicator_id`;
- `run_id`;
- `capsule_id`;
- `start_timestamp`;
- `end_timestamp`;
- `valid_only`;
- `persist`.

O método recupera a fórmula, calcula os valores e aplica a agregação definida no indicador. Quando `persist=True`, grava o resultado em `indicator_values`.

### Método `evaluate_study_indicators()`

Executa todos os indicadores cadastrados no estudo.

```python
from analytics.indicators import evaluate_study_indicators

result = evaluate_study_indicators(
    conn=conn,
    study_id="THERMAL_STUDY",
    run_id="RUN_001",
    capsule_id="CAPSULE_001",
    persist=True
)

print(result)
```

Pode ser utilizado por cápsula ou diretamente por período.

**Observação:** a agregação `duration` do indicador representa o tempo entre amostras consecutivas. Para duração de estados operacionais, utilizar `condition_intervals`.

## 11. Agregações — `agregations.py`

### Método `aggregate_indicators()`

Consolida indicadores previamente calculados e armazenados em `indicator_values`.

```python
from analytics.agregations import aggregate_indicators

result = aggregate_indicators(
    conn=conn,
    study_id="THERMAL_STUDY",
    aggregation="mean",
    group_by=["indicator", "capsule_type"],
    run_id="RUN_001",
    persist=True
)

print(result)
```

Agregações disponíveis:

- `mean`;
- `weighted_mean`;
- `sum`;
- `min`;
- `max`;
- `count`;
- `std`;
- `median`;
- `first`;
- `last`;
- `duration`.

Agrupamentos disponíveis:

- `indicator`;
- `study`;
- `run`;
- `capsule`;
- `capsule_type`;
- `day`;
- `week`;
- `month`.

A combinação desses parâmetros permite consolidar resultados entre cápsulas, execuções e períodos.

**Limitação atual:** a implementação utiliza `INNER JOIN` com `capsules`. Resultados sem `capsule_id` não entram na consolidação. A execução integrada registra esse cenário como aviso quando calcula indicadores diretamente por período.

## 12. Execução integrada — `batch_analysis.py`

Este módulo coordena o fluxo completo de um estudo.

### Método `run_study()`

É o ponto de entrada para executar um estudo cadastrado.

```python
from analytics.batch_analysis import run_study

result = run_study(
    conn=conn,
    study_id="THERMAL_STUDY"
)

print(result)
```

Parâmetros:

| Parâmetro | Descrição |
|---|---|
| `conn` | Conexão DuckDB |
| `study_id` | Identificador do estudo |
| `start_timestamp` | Início opcional do período |
| `end_timestamp` | Fim opcional do período |
| `valid_only` | Considera somente amostras válidas |
| `persist` | Controla a persistência dos indicadores e agregações |

Sem período informado, o método utiliza o intervalo disponível em `process_samples`.

### Etapas executadas

```text
run_study()
    |
    v
Carregar definição do estudo
    |
    v
Criar registro em study_runs
    |
    v
Avaliar condições
    |
    v
Detectar intervalos
    |
    v
Criar cápsulas
    |
    v
Calcular indicadores
    |
    v
Consolidar resultados
    |
    v
Atualizar status do run
```

### Comportamento da execução

Cada chamada gera um `run_id` exclusivo.

O registro é criado com status `RUNNING`.

Ao concluir todas as etapas, o status é atualizado para `SUCCESS`.

Se ocorrer uma exceção, o status é atualizado para `FAILED` e a mensagem do erro é registrada em `study_runs`.

Os resultados que já tiverem sido persistidos antes da falha são preservados. Uma nova execução gera outro `run_id`; ela não representa uma retomada automática da execução anterior.

### Configuração do estudo

O campo `config` permite controlar parâmetros da execução.

Exemplo:

```python
config = {
    "max_gap_seconds": 120,
    "merge_gap_seconds": 30,

    "capsule_types": {
        "TEMP_HIGH": "EVENTO_TEMPERATURA",
        "PRODUCTION_STATE": "ESTADO_PRODUCAO"
    },

    "aggregation": "mean",

    "aggregation_group_by": [
        "indicator",
        "capsule_type"
    ]
}
```

Também é possível definir parâmetros por condição:

```python
config = {
    "max_gap_seconds": {
        "TEMP_HIGH": 120,
        "PRODUCTION_STATE": 60
    },

    "merge_gap_seconds": {
        "TEMP_HIGH": 30,
        "PRODUCTION_STATE": 10
    }
}
```

## 13. Exemplo de utilização completa

O exemplo considera que as definições já foram cadastradas no banco.

```python
import duckdb

from config.settings import DUCKDB_PATH
from analytics.schema import create_analytics_schema
from analytics.batch_analysis import run_study

def main():
    conn = duckdb.connect(str(DUCKDB_PATH))

    try:
        create_analytics_schema(conn)

        result = run_study(
            conn=conn,
            study_id="THERMAL_STUDY",
            valid_only=True,
            persist=True
        )

        print("=" * 60)
        print("RESULTADO DA EXECUÇÃO")
        print("=" * 60)

        print(f"Run: {result['run_id']}")
        print(f"Estudo: {result['study_name']}")
        print(f"Status: {result['status']}")
        print(f"Linhas analisadas: {result['rows_processed']}")
        print(f"Cápsulas criadas: {result['capsules_created']}")

        if result["warnings"]:
            print("\nAVISOS:")
            for warning in result["warnings"]:
                print(f"- {warning}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
```

## 14. Consultar histórico das execuções

Consultar as últimas execuções:

```sql
SELECT
    run_id,
    study_id,
    study_version,
    started_at,
    finished_at,
    status,
    source_start,
    source_end,
    rows_processed,
    error_message
FROM study_runs
ORDER BY started_at DESC
LIMIT 20;
```

Consultar cápsulas de uma execução:

```sql
SELECT
    capsule_id,
    capsule_type,
    start_timestamp,
    end_timestamp
FROM capsules
WHERE run_id = 'RUN_ID'
ORDER BY start_timestamp;
```

Consultar indicadores calculados:

```sql
SELECT
    run_id,
    indicator_id,
    capsule_id,
    start_timestamp,
    end_timestamp,
    value,
    sample_count
FROM indicator_values
WHERE run_id = 'RUN_ID'
ORDER BY start_timestamp;
```

Consultar resultados consolidados:

```sql
SELECT
    run_id,
    study_id,
    result_type,
    result_key,
    result_value,
    created_at
FROM study_results
WHERE run_id = 'RUN_ID'
ORDER BY created_at;
```

## 15. Regras de desenvolvimento

1. Não implementar regras específicas de um estudo dentro dos módulos genéricos.
2. Condições devem ser cadastradas em `condition_definitions`.
3. Fórmulas devem ser cadastradas em `formula_definitions`.
4. Indicadores devem referenciar fórmulas existentes.
5. Estudos devem declarar suas dependências.
6. Cada execução deve possuir um `run_id`.
7. Os módulos analíticos devem consumir `process_samples`, sem consultar diretamente o SQL Server.
8. A camada raw `cdc_events` deve permanecer imutável.
9. Não atribuir significado físico a uma tag sem validação.
10. Resultados precisam manter rastreabilidade até a execução que os produziu.
11. Novos estudos devem reutilizar o motor sempre que possível.
12. Não interpretar ausência de correspondências como erro de execução sem avaliar a condição e os dados.

## 16. Limitações e próximas evoluções

| Prioridade | Evolução | Objetivo |
|---|---|---|
| 1 | Revisar `agregations.py` | Incluir resultados sem cápsulas e consolidar diretamente por execução/período |
| 2 | Validar integração em dados reais | Confirmar intervalos, cápsulas e indicadores |
| 3 | Melhorar processamento em lotes | Evitar carregar históricos extensos integralmente na memória |
| 4 | Criar consultas de resultados | Facilitar consumo por relatórios e aplicações |
| 5 | Implementar estudos independentes | Aplicar o motor a diferentes problemas de processo |
| 6 | Criar interface analítica | Permitir configurar e executar estudos sem alterar código |

O motor analítico deve permanecer independente dos estudos. A evolução dos casos de uso deve ocorrer principalmente por novas definições de condições, fórmulas, indicadores e estudos, sem criar uma implementação isolada para cada análise.