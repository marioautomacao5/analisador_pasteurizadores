# Plataforma de Análise de Pasteurização — Add-on de interface

## 1. Objetivo

Este pacote adiciona uma interface de análise de processo inspirada nos fluxos do SEEQ, utilizando o motor analítico já existente no projeto `analisador_pasteurizadores`.

**É um add-on:** não substitui `app.py`, não altera o código de aquisição CDC, não altera `processing/`, `acquisition/`, `database/`, `config/` ou os módulos existentes de `analytics/`.

O ponto de entrada da interface é `dashboard.py`. O coletor continua sendo executado separadamente por `python app.py`.

## 2. Funcionalidades incluídas

| Área | O que permite fazer | Persistência |
|---|---|---|
| Visão geral | Ver período, amostras, sinais, Conditions e Capsules | Somente leitura |
| Signal Explorer | Consultar catálogo, metadados, tendência, estatísticas e CSV | Somente leitura |
| Value Search | Buscar valores acima/abaixo de limites, igualdade, faixas e nulos | Somente leitura |
| Signal Cleansing | Aplicar mediana, média móvel, interpolação e filtro Hampel | Prévia; receita e série tratada em tabelas `ui_*` |
| Conditions | Criar regras simples, compostas AND/OR e expressões JSON aninhadas | Motor `condition_definitions` |
| Formula | Criar fórmulas matemáticas, avaliar e materializar sinais derivados | Motor de fórmulas e tabelas `ui_*` |
| Indicadores | Associar fórmulas a agregações por Capsule | `indicator_definitions` e resultados do motor |
| Estudos e ciclos | Criar estudo, selecionar Conditions/indicadores, definir gaps e executar | `study_definitions`, `study_runs` e resultados |
| Batch Detection | Inspecionar intervalos, duração, transições e linha do tempo | Somente leitura dos resultados |
| Capsules e alinhamento | Filtrar Capsules e sobrepor curvas no tempo relativo (0–100%) | Somente leitura |
| Golden Batch | Criar perfil de referência por média/mediana e bandas em desvios padrão | Tabelas `ui_reference_*` |
| Deviation Search | Comparar ciclos com perfil e quantificar pontos fora da banda | Cálculo retrospectivo |
| Organizer | Consultar ativos e execuções e exportar definições JSON | Exportação local pelo navegador |

### Limites funcionais desta implantação

- A busca de desvios é retrospectiva; não é um sistema de alarmes em tempo real.
- O alinhamento é normalização linear de duração para 0–100%; não implementa DTW.
- Signal Cleansing grava receitas e séries tratadas em tabelas isoladas `ui_*`; ainda não substitui automaticamente o sinal bruto nas avaliações do motor.
- Fórmulas materializadas ficam em `ui_derived_signal_values`; não são adicionadas como colunas a `process_samples`.
- Golden Batch é calculado para um sinal por perfil. Perfis multivariáveis e aprovação formal de ciclos podem ser evoluídos depois dos testes integrados.
- O significado operacional de cada sinal deve ser validado com o processo e a instrumentação. A interface não presume que uma etapa selecionada no supervisório seja prova do estado físico.

## 3. Arquitetura

```text
SQL Server CDC
     |
     v
app.py (coletor existente)
     |
     v
DuckDB: cdc_events -> process_samples + signal_mapping
     |
     +---------------------> analytics/ (motor existente)
     |                            |
     |                            +--> Conditions / Studies / Runs
     |                            +--> Intervals / Capsules / Indicators
     |
     +---------------------> dashboard.py (Streamlit)
                                  |
                                  +--> services/ (acesso e orquestração)
                                  +--> ui/pages/ (telas)
                                  +--> ui_* (artefatos derivados da interface)
```

A interface lê `process_samples` e `signal_mapping`. As definições e execuções analíticas usam o motor existente. Os resultados exploratórios próprios da interface são gravados em tabelas `ui_*`, separadas das tabelas brutas.

## 4. Instalação no Windows / PowerShell

1. Faça uma cópia de segurança da pasta do projeto.
2. Extraia o ZIP deste add-on na raiz de `analisador_pasteurizadores`.
3. Quando o Windows perguntar, não substitua arquivos do projeto. Os caminhos deste pacote foram projetados para serem adicionais à versão-base enviada.
4. Ative o ambiente virtual:

```powershell
.\.venv-1\Scripts\Activate.ps1
```

5. Instale as dependências da interface:

```powershell
python -m pip install -r .\requirements-ui.txt
```

`requirements-ui.txt` inclui o `requirements.txt` original e acrescenta Streamlit, Plotly e NumPy. O arquivo original de dependências não é substituído.

## 5. Diagnóstico e inicialização

A partir da raiz do projeto:

```powershell
python -m diagnostics.check_ui
python -m diagnostics.smoke_test_ui
```

O diagnóstico verifica o caminho do DuckDB, as tabelas de aquisição, período disponível e quantidade de sinais analíticos. O smoke test também valida dependências, consulta um sinal real e testa a função de limpeza em memória. Ambos são somente leitura em relação ao DuckDB.

Verifique a sintaxe dos módulos adicionais:

```powershell
python -m compileall .\dashboard.py .\ui .\services .\diagnostics
```

Inicie a interface:

```powershell
streamlit run dashboard.py
```

Abra o endereço local exibido pelo Streamlit, normalmente `http://localhost:8501`.

## 6. Atenção: DuckDB e execução simultânea

O DuckDB permite múltiplas leituras, mas a aplicação utiliza conexões de escrita para cadastrar Conditions, fórmulas, estudos e perfis. O coletor `app.py` mantém uma conexão de escrita.

**Durante a primeira rodada de testes da interface, encerre o coletor com `Ctrl+C` antes de iniciar o Streamlit.** Não inicie duas instâncias escritoras sobre o mesmo arquivo DuckDB. Depois de terminar os testes, feche o Streamlit e reinicie `python app.py`.

A interface abre conexões de leitura como `read_only=True` e abre conexão de escrita apenas nas ações que persistem configurações ou resultados.

## 7. Como testar todas as funcionalidades

Siga esta ordem para validar dependências de cada módulo.

### Teste 1 — Signal Explorer

1. Abra `Explorador de sinais`.
2. Pesquise `TT07`.
3. Defina o período disponível.
4. Consulte tendência, estatísticas e exporte CSV.
5. Confirme unidade, escala e comportamento com os dados do supervisório.

### Teste 2 — Value Search

1. Abra `Value Search`.
2. Selecione `TT07`.
3. Teste `Maior que`, `Menor que` e `Entre` com limites coerentes com a engenharia.
4. Confira os horários retornados no gráfico e CSV.

### Teste 3 — Signal Cleansing

1. Selecione um sinal e período.
2. Compare mediana móvel, média móvel, interpolação e Hampel.
3. Observe a série original e a tratada.
4. Salve a receita.
5. Persista a série tratada na camada derivada.
6. Confirme que `process_samples` não foi alterada. Os registros tratados aparecem em `ui_cleansing_runs` e `ui_cleansed_samples`.

### Teste 4 — Conditions

1. Crie uma Condition simples com o construtor visual.
2. Crie uma Condition composta com duas ou mais regras em AND/OR.
3. Se necessário, use o editor JSON para composições aninhadas ou NOT.
4. Avalie a Condition no intervalo de dados escolhido.
5. Verifique total de amostras, correspondências, percentual e prévia.

Operadores suportados pelo motor: `greater_than`, `greater_equal`, `less_than`, `less_equal`, `equal`, `not_equal`, `between`, `is_null`, `is_not_null`, `and`, `or`, `not`.

### Teste 5 — Fórmulas e indicadores

1. Crie uma fórmula com dois sinais (por exemplo, diferença entre TT07 e TT06), respeitando a lógica do processo.
2. Avalie a fórmula no período.
3. Materialize o sinal derivado.
4. Confira o registro em `ui_derived_signal_runs` e `ui_derived_signal_values`.
5. Cadastre um indicador associado à fórmula e selecione a agregação desejada.

Operadores matemáticos do motor: `add`, `subtract`, `multiply`, `divide`, `abs`, `sqrt`, `power`, `round`, `min`, `max`.

### Teste 6 — Estudos e ciclos

1. Selecione as Conditions que representam estados ou eventos de interesse.
2. Configure o tipo de Capsule, lacuna máxima e intervalo de união.
3. Associe indicadores, se existirem.
4. Salve e execute o estudo.
5. Registre o `run_id` e verifique status, intervalos, Capsules e indicadores.

A qualidade da segmentação depende da definição correta das Conditions. Use sinais físicos e valide as regras com a operação; não classifique Produção apenas por uma única válvula ou pelo número de etapa do supervisório.

### Teste 7 — Batch Detection

1. Selecione uma execução.
2. Confira os intervalos detectados e durações.
3. Inspecione a linha do tempo por Condition.
4. Exporte os intervalos para CSV.

### Teste 8 — Capsules e alinhamento

1. Filtre o tipo de Capsule.
2. Selecione um sinal e pelo menos dois ciclos.
3. Alinhe as curvas por percentual de duração.
4. Compare perfis e exporte o conjunto alinhado.

### Teste 9 — Golden Batch

1. Selecione Capsules que representem ciclos aprovados e comparáveis.
2. Escolha o sinal de referência.
3. Defina resolução e largura da banda em σ.
4. Construa e salve o perfil.
5. Verifique média, mediana, desvio padrão e limites.

Não misture ciclos de estados, produtos ou condições operacionais diferentes sem uma justificativa de engenharia.

### Teste 10 — Deviation Search

1. Selecione o Reference Profile.
2. Selecione um ou mais ciclos para comparar.
3. Defina o percentual de pontos fora da banda para classificar desvio relevante.
4. Confira curva, pontos fora da banda e desvio máximo.

### Teste 11 — Organizer

Confira Studies, Conditions, Formulas, Indicators, Runs e receitas de limpeza. Exporte as definições para JSON para controle de versão e documentação.

## 8. Arquivos adicionados

```text
dashboard.py
requirements-ui.txt
README-PLATAFORMA-ANALITICA.md
LEIA-ME-ADDON.md
services/
  __init__.py
  db.py
  catalog.py
  analytics_service.py
  profile_service.py
  workbench.py
ui/
  __init__.py
  layout.py
  components.py
  pages/
    __init__.py
    home.py
    signals.py
    value_search.py
    cleansing.py
    conditions.py
    formulas.py
    cycles.py
    batch_detection.py
    alignment.py
    golden_batch.py
    operations.py
    organizer.py
diagnostics/
  check_ui.py
  smoke_test_ui.py
```

### Responsabilidade dos serviços

- `services/db.py`: abre e fecha conexões DuckDB e verifica tabelas.
- `services/catalog.py`: lê catálogo e amostras de sinais.
- `services/analytics_service.py`: adapta os modelos/repositório/orquestrador do motor analítico existente.
- `services/profile_service.py`: cria e compara Reference Profiles e curvas normalizadas de Capsules.
- `services/workbench.py`: Value Search, limpeza, persistência de séries derivadas, consultas de intervalos e alinhamento.

### Responsabilidade das telas

- `home.py`: visão geral.
- `signals.py`: Signal Explorer.
- `value_search.py`: busca por critérios de valor.
- `cleansing.py`: tratamento exploratório e receitas.
- `conditions.py`: construtor visual e editor JSON de Conditions.
- `formulas.py`: fórmulas, sinais derivados e indicadores.
- `cycles.py`: definição e execução de estudos.
- `batch_detection.py`: inspeção de intervalos de estado.
- `alignment.py`: filtro de Capsules e alinhamento de ciclos.
- `golden_batch.py`: perfis de referência.
- `operations.py`: pesquisa retrospectiva de desvios.
- `organizer.py`: inventário e exportação de ativos.

## 9. Segurança e integridade

- Nenhuma credencial é solicitada pela interface.
- Não altere `.env` para executar o dashboard.
- O add-on não executa comandos no Elipse E3 ou no PLC.
- Não altera nem apaga `cdc_events`, `process_samples` ou `signal_mapping`.
- As novas tabelas próprias da interface começam com `ui_`.
- Não apague banco, tabelas, checkpoints ou histórico para testar a interface.
- Faça backup do DuckDB antes de testes de gravação.

## 10. Estado da implantação

O pacote é uma implantação funcional de interface e fluxo analítico para testes integrados. A compilação sintática dos módulos adicionais é verificada antes da entrega. A validação final de execução deve ser feita no ambiente Windows do projeto, usando o DuckDB real, porque o arquivo de banco e o ambiente virtual local não acompanham o ZIP do código.

Registre erros com: tela, ação, horário, mensagem completa, `run_id` (quando houver) e período de dados utilizado. Corrija os problemas em lote após percorrer a sequência de testes, evitando mudanças isoladas antes de conhecer o comportamento integrado.

## 9. Cálculo discreto de sinais — integral e derivadas

A área **Fórmulas e indicadores** agora inclui o bloco **Cálculo discreto — geração de sinais derivados**, separado das fórmulas algébricas existentes.

### Operações disponíveis

- **Integral acumulada:** integração numérica pela regra dos trapézios, usando o intervalo real entre timestamps. Exemplo: vazão em m³/h integrada em horas gera volume em m³.
- **Derivada:** primeira até quinta ordem, com diferenças numéricas (`numpy.gradient`) e coordenadas temporais reais, inclusive para amostragem irregular.
- **Segmentação por Condition:** calcula apenas enquanto a Condition estiver verdadeira; ao sair e voltar à condição, inicia novo segmento. A integral reinicia no valor inicial configurado.
- **Proteção contra lacunas:** não calcula atravessando intervalos maiores que o gap máximo configurado; o próximo trecho inicia novo segmento.
- **Valores inválidos:** nulos/NaN interrompem o segmento e não são interpolados automaticamente.
- **Pré-visualização:** gráfico, tabela com valor original/derivado, contagem de amostras válidas e exportação CSV.
- **Materialização:** salva metadados e valores em `ui_calculus_runs` e `ui_calculus_values`, sem adicionar colunas ou alterar `process_samples`.

### Exemplos de aplicação

- Integral de uma vazão: totalização de volume em um período, ciclo ou estado operacional.
- Derivada de TT07: taxa instantânea aproximada de aquecimento/resfriamento em °C/min, caso a unidade temporal escolhida seja minuto e a unidade de origem seja °C.
- Segunda derivada de temperatura: variação da taxa de aquecimento/resfriamento, com atenção especial à amplificação de ruído.

### Cuidados de engenharia

1. Selecione a unidade temporal coerente com a unidade de engenharia do sinal. Por exemplo, para vazão em m³/h, selecione **Hora** para obter volume em m³. Para vazão em L/min, selecione **Minuto** para obter litros.
2. Informe manualmente a unidade de saída; o sistema não presume unidade física dos tags.
3. Ajuste o gap máximo à frequência real de aquisição. Um limite muito baixo reinicia o cálculo excessivamente; um limite muito alto pode integrar através de períodos sem dados.
4. Uma Condition selecionada segmenta o cálculo. Cada trecho verdadeiro descontínuo começa no valor inicial configurado; fora da Condition, o resultado fica nulo.
5. Derivadas de ordem superior são sensíveis a ruído. Compare com a série original e avalie o Signal Cleansing antes de usar o resultado para conclusões de processo.
6. O limite padrão de consulta é 250.000 amostras por execução. Para períodos maiores, divida a análise em intervalos menores.

### Testes sintéticos

Na raiz do projeto, com o ambiente virtual ativado:

```powershell
python -m unittest discover -s .\diagnostics -p "test_calculus.py" -v
```

Os testes cobrem integral constante, regra dos trapézios, derivada linear irregular, segunda derivada de uma função quadrática, gaps, reinício por Condition, NaN e timestamps duplicados. Eles não escrevem no DuckDB.
