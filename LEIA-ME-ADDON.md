# Atualização do add-on — Pasteurização Analytics

Este ZIP atualiza o add-on de interface da plataforma de análise. Extraia-o sobre a pasta do projeto `analisador_pasteurizadores`, permitindo substituir **somente os arquivos do add-on** que já existiam (`dashboard.py`, `services/`, `ui/`, `diagnostics/` e documentação). Não substitua `app.py`, `.env`, `config/`, `acquisition/`, `processing/`, `database/`, `analytics/` ou o banco DuckDB.

## Instalação / atualização

```powershell
.\.venv-1\Scripts\Activate.ps1
python -m pip install -r .\requirements-ui.txt
python -m compileall .\dashboard.py .\ui .\services .\diagnostics
python -m diagnostics.check_ui
python -m diagnostics.smoke_test_ui
python -m unittest discover -s .\diagnostics -p "test_calculus.py" -v
streamlit run dashboard.py
```

Durante testes que gravam no DuckDB, encerre o coletor `python app.py` com `Ctrl+C` antes de iniciar o Streamlit, para evitar dois escritores simultâneos.

## Novidade desta versão

Em **Fórmulas e indicadores**, o bloco **Cálculo discreto** permite integral acumulada e derivadas de 1ª a 5ª ordem, tempo em segundos/minutos/horas, gap máximo, valor inicial, segmentação por Condition, prévia gráfica, CSV e persistência isolada em `ui_calculus_runs` / `ui_calculus_values`.

A integração usa a regra dos trapézios e timestamps reais. Não cruza gaps, não interpola NaN e reinicia em cada trecho ativo da Condition. Informe a unidade física de saída de acordo com a unidade real do sinal de origem.

Consulte `README-PLATAFORMA-ANALITICA.md` para detalhes funcionais, cuidados de engenharia e roteiro de testes.
