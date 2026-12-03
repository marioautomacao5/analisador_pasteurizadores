# Serviço central DuckDB v1
Extraia o conteúdo na raiz do projeto, sem sobrescrever arquivos existentes.
Ative a venv e execute:
```powershell
.\scripts\install_central.ps1
python -m unittest discover -s tests -p test_central_service.py
.\scripts\start_central.ps1
```
Em outro terminal: `.\scripts\test_central.ps1`.
API local: http://127.0.0.1:8765/docs.

O banco isolado é data/central_service_test.duckdb. A aquisição está desligada.
Após validar, configure as credenciais em .env.central (SQL_USER_PET e SQL_PASSWORD_PET,
ou SQL_USER e SQL_PASSWORD; sufixos SIG01, SIG02, SIG03 para outras origens).
Não versione .env.central: acrescente esse nome ao .gitignore local.
Ative CENTRAL_ENABLE_ACQUISITION=true somente quando autorizado.
PET é a única origem habilitada inicialmente em sources.json.
A primeira coleta começa no min_lsn retido; não há backfill anterior ao CDC.
A conexão SQL usa certificado confiado sem validação; revise conforme a política da rede.

A fila central serializa gravações e consultas. Cada lote é transacional;
o checkpoint avança apenas após consumir todo o intervalo. Replays são deduplicados.
Não execute múltiplos processos sobre o mesmo arquivo.
Não exponha a API sem autenticação e TLS.
Esta versão não migra process_samples, signal_mapping, analytics ou Streamlit.
O coletor e dashboard antigos permanecem intactos e não usam o novo serviço.
Não há garantia de compatibilidade com o SQL Server real antes dos testes locais.
