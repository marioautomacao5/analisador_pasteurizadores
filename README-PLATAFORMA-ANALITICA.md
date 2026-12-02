# Pasteurização Analytics — Interface de análise de processo

## 1. Objetivo

Este pacote adiciona uma interface Streamlit e serviços de integração ao projeto `analisador_pasteurizadores`. Ele foi construído para utilizar o motor já existente em `analytics/`, o catálogo `signal_mapping` e a tabela larga `process_samples`.

**Não substitui nem modifica** `app.py`, `acquisition/`, `database/`, `processing/`, `analytics/`, `config/` ou os dados existentes. O novo ponto de entrada é `dashboard.py`.

O pacote entrega uma primeira implementação funcional dos fluxos de exploração, Conditions, fórmulas, segmentação, Capsules, Reference Profile e comparação de desvios. Não é uma cópia integral do SEEQ e não executa comandos no PLC ou supervisório.

## 2. Arquitetura

```text
Elipse E3 / SQL Server CDC
          |
          v
       app.py
          |
          v
   cdc_events (DuckDB)
          |
          v
 processing.process_samples
          |
          +------ signal_mapping
          |
          v
    process_samples
          |
          v
   analytics existente
   |       |        |
Conditions Fórmulas Estudos / Runs
                   |
                Intervals
                   |
                Capsules
                   |
          ui_reference_profiles
                   |
             Golden Batch
                   |
           Desvio por ciclo
```

A interface chama as funções existentes:
- `analytics.repository`: grava e consulta definições;
- `analytics.conditions.evaluate_condition`: avalia Conditions;
- `analytics.formulas.evaluate_formula`: calcula fórmulas;
- `analytics.batch_analysis.run_study`: executa estudo, segmenta intervalos e gera Capsules;
- `analytics.schema.create_analytics_schema`: garante as tabelas do motor analítico.

A camada adicional de Golden Batch grava apenas duas tabelas próprias:
- `ui_reference_profiles`;
- `ui_reference_profile_points`.

Essas tabelas são criadas pela interface, se necessário. Não altera as tabelas operacionais nem as tabelas analíticas já existentes.

## 3. Arquivos adicionados

| Arquivo | Responsabilidade |
|---|---|
| `dashboard.py` | Inicializa o Streamlit e direciona a navegação |
| `requirements-ui.txt` | Dependências adicionais da interface |
| `ui/layout.py` | Configuração visual e menu lateral |
| `ui/components.py` | Componentes reutilizáveis para período e mensagens de erro |
| `ui/pages/home.py` | Indicadores gerais e período de dados |
| `ui/pages/signals.py` | Catálogo e tendência temporal dos sinais |
| `ui/pages/cleansing.py` | Prévia de suavização e interpolação, sem gravar sobre a fonte |
| `ui/pages/conditions.py` | Cadastro, edição e avaliação de Conditions |
| `ui/pages/formulas.py` | Fórmulas matemáticas, sinais derivados e cadastro de indicadores |
| `ui/pages/cycles.py` | Criação de estudos, detecção de intervalos e geração de Capsules |
| `ui/pages/golden_batch.py` | Alinhamento temporal e perfil de referência |
| `ui/pages/operations.py` | Comparação de uma Capsule com a banda de referência |
| `ui/pages/organizer.py` | Consulta de estudos, definições e execuções |
| `services/db.py` | Abertura controlada do DuckDB e introspecção de tabelas |
| `services/catalog.py` | Leitura segura do catálogo e dos valores de sinais |
| `services/analytics_service.py` | Adaptador para as APIs reais do motor `analytics/` |
| `services/profile_service.py` | Alinhamento de Capsules, persistência de perfis e cálculo de desvios |
| `diagnostics/check_ui.py` | Diagnóstico de tabelas e catálogo antes de abrir a interface |

## 4. Instalação

Abra o PowerShell na raiz do projeto:

```powershell
.\.venv-1\Scripts\Activate.ps1
python -m pip install -r .equirements-ui.txt
```

O pacote usa o `requirements.txt` original e instala apenas Streamlit, Plotly e NumPy como dependências adicionais.

## 5. Diagnóstico antes da execução

Com o ambiente virtual ativado:

```powershell
python .\diagnostics\check_ui.py
```

O diagnóstico verifica a existência de `cdc_events`, `process_samples` e `signal_mapping`, consulta o período armazenado e conta os sinais analíticos.

Se `process_samples` ou `signal_mapping` estiverem ausentes, execute o processamento já existente no projeto:

```powershell
python -m processing.process_samples
```

Não execute esse processamento novamente se a transformação já estiver atualizada e validada, a menos que exista uma razão técnica para fazê-lo.

## 6. Executar a interface

```powershell
streamlit run dashboard.py
```

O Streamlit exibirá o endereço local no terminal. Normalmente será `http://localhost:8501`.

A aquisição CDC continua tendo seu próprio ponto de entrada:

```powershell
python app.py
```

### Atenção: concorrência do DuckDB

O DuckDB em arquivo possui restrições de concorrência entre processos. O coletor `app.py` mantém uma conexão de escrita aberta durante sua execução. Portanto, **não presuma que o coletor e a interface possam acessar simultaneamente o mesmo arquivo DuckDB**.

Para esta primeira versão, valide o acesso com o coletor parado. Caso o DuckDB informe que o arquivo está bloqueado, encerre a interface, confirme que o coletor foi encerrado corretamente e tente novamente. Não apague o banco nem os checkpoints para resolver bloqueio.

Para operação contínua com aquisição e dashboard simultâneos, a evolução arquitetural recomendada é separar a escrita em um único processo/serviço e disponibilizar leitura por uma camada intermediária, ou migrar a persistência compartilhada para um banco servidor. Isso não foi implementado neste addon.

## 7. Como usar cada tela

### 7.1 Visão geral
Mostra período disponível, total de amostras, amostras válidas, quantidade de sinais e Conditions cadastradas.

### 7.2 Explorador de sinais
Selecione um sinal, informe o intervalo de data/hora e consulte a tendência. O catálogo é lido de `signal_mapping`, mas somente tags que também existem como colunas em `process_samples` são exibidas.

Preencha unidade, área, função e limites de engenharia no catálogo de acordo com a documentação do instrumento. A interface não inventa esses metadados.

### 7.3 Preparação de sinais
Aplica mediana móvel, média móvel ou interpolação linear para comparar o sinal original com uma prévia tratada. O resultado é temporário e não substitui a amostra histórica. A janela é expressa em quantidade de amostras, não em segundos.

### 7.4 Conditions
O editor aceita JSON estruturado conforme `analytics.conditions`. Exemplo de temperatura TT07 entre 98 e 103 °C:

```json
{
  "operator": "and",
  "conditions": [
    {"operator": "greater_equal", "signal": "TT07", "value": 98},
    {"operator": "less_equal", "signal": "TT07", "value": 103}
  ]
}
```

Operadores disponíveis: `greater_than`, `greater_equal`, `less_than`, `less_equal`, `equal`, `not_equal`, `between`, `is_null`, `is_not_null`, `and`, `or`, `not`.

A avaliação considera somente amostras `quality_status='VALID'`. A definição é persistida no repositório do motor analítico.

### 7.5 Fórmulas e sinais derivados
O editor usa a estrutura recursiva de `analytics.formulas`. Exemplo:

```json
{
  "operator": "subtract",
  "left": {"signal": "TT07"},
  "right": {"value": 100}
}
```

Operadores disponíveis: `add`, `subtract`, `multiply`, `divide`, `abs`, `sqrt`, `power`, `round`, `min`, `max`.

As fórmulas são avaliadas sob demanda. Indicadores podem ser associados a uma fórmula com agregações `mean`, `sum`, `min`, `max`, `count`, `first`, `last` ou `std`. O cálculo persistido de indicadores por Capsule ocorre quando o estudo é executado com os indicadores associados.

### 7.6 Ciclos e Capsules
Primeiro cadastre Conditions que descrevam os estados ou ciclos de interesse. Em seguida, crie um estudo, selecione as Conditions e execute o período.

O motor `run_study` cria:
- um registro em `study_runs`;
- intervalos em `condition_intervals`;
- Capsules em `capsules`;
- valores de indicadores, quando o estudo tiver indicadores configurados.

O parâmetro de lacuna máxima encerra um intervalo quando há uma interrupção de dados superior ao limite. O agrupamento de intervalos controla quando intervalos próximos podem compor uma Capsule.

**Importante para o pasteurizador PET:** não classifique produção apenas pela válvula de envasadora aberta/fechada e não trate `STEP_NO_UHT` isoladamente como prova de estado físico. Use Conditions que cruzem sinais físicos validados. O arquivo `Mapeamento de condições pasteurizador PET.txt` é uma referência de processo; alguns critérios nele estão explicitamente marcados como pendentes de confirmação. Não transforme hipóteses em regras automáticas sem validação.

### 7.7 Golden Batch / Reference Profile
Selecione o sinal e duas ou mais Capsules representativas. O serviço alinha cada ciclo em 0–100% da duração, interpola os valores para uma grade comum e calcula média, mediana, desvio padrão e bandas de tolerância (média ± k desvios padrão).

O perfil é salvo nas tabelas `ui_reference_profiles` e `ui_reference_profile_points`. Escolha ciclos de referência comparáveis: mesmo produto/receita e condições operacionais compatíveis. Não misture CIP, água/push e produção em um mesmo perfil.

Com apenas uma Capsule, o desvio padrão fica zerado e as bandas coincidem com a curva média; por isso, prefira múltiplos ciclos comparáveis.

### 7.8 Desvios e operação
Selecione uma Capsule e um perfil. A tela alinha o ciclo e identifica os pontos fora da banda inferior/superior. O percentual exibido é a fração de pontos alinhados fora da banda, não uma probabilidade estatística nem um diagnóstico automático de falha.

### 7.9 Organizer / Estudos
Consulta definições cadastradas, estudos e as últimas execuções registradas em `study_runs`.

## 8. Primeiro estudo recomendado — Nível 1

Comece com segmentação de estados e rastreabilidade básica. Faça o cadastro e validação gradual de Conditions para:
- Produção;
- Recirculação de produto;
- Água/Push;
- CIP;
- Parada.

O mapeamento de processo fornecido indica sinais relevantes como TT07, TT08 e FT01, mas os limites dependentes de receita e os critérios de algumas etapas precisam ser confirmados. Antes de habilitar uma Condition como regra operacional, confira tendências, frequência de amostragem, qualidade e coerência com o histórico do supervisório.

Não use esta primeira interface para atuar sobre válvulas, bombas, PLC ou permissivos de segurança.

## 9. Limitações conhecidas desta versão

1. A interface foi construída com base no código fonte enviado, mas precisa ser executada contra o `analytics.duckdb` real para validar nomes de colunas, conteúdo do catálogo e disponibilidade do arquivo.
2. O pacote não contém cópia do banco DuckDB nem credenciais.
3. Signal Cleansing é prévia exploratória; não persiste séries tratadas.
4. Value Search é realizado por meio das Conditions e dos operadores disponíveis no motor; ainda não existe um editor visual de arrastar-e-soltar.
5. Golden Batch é persistido em tabelas próprias do addon; não altera o schema original do motor.
6. A comparação atual usa alinhamento linear de tempo normalizado; não implementa DTW nem alinhamento por eventos.
7. A detecção de desvios é retrospectiva, não um serviço de alarme em tempo real.
8. Não há inferência automática de lote, produto ou receita se esses dados não estiverem disponíveis/validados nas amostras.
9. A execução simultânea com o coletor CDC não é garantida devido ao modelo de bloqueio do DuckDB em arquivo.

## 10. Segurança e preservação

- Não inclua `.env`, senhas, arquivos DuckDB, logs ou ambientes virtuais no controle de versão.
- Não altere tabelas do SQL Server nem o CDC a partir da interface.
- As telas usam apenas dados históricos e APIs analíticas.
- Faça backup do DuckDB antes de executar estudos extensos ou operações de persistência analítica.
- As definições e resultados criados pela interface são dados analíticos novos; os eventos CDC e as amostras originais não são reescritos.

## 11. Ordem recomendada de validação

1. `python diagnostics/check_ui.py`
2. `streamlit run dashboard.py`
3. Validar catálogo e tendência de TT07, TT08 e FT01.
4. Criar uma Condition simples e avaliar o percentual de correspondência.
5. Criar fórmula derivada e conferir os valores calculados.
6. Criar estudo com uma Condition já validada e revisar os intervalos.
7. Gerar Capsules e conferir início/fim no histórico.
8. Selecionar ciclos equivalentes e gerar Reference Profile.
9. Comparar uma Capsule independente com o perfil e revisar os desvios no gráfico e no processo.

**Critério de aceite:** não considerar uma regra operacional confiável apenas porque a execução técnica terminou sem erro. A regra precisa produzir intervalos coerentes com as tendências e com o registro histórico do pasteurizador.
