# Historical Backfill — piloto conservador

Base: ZIP recebido em 11/12/2026. Não substitui sources.json, credenciais ou bancos. Os quatro equipamentos já têm instâncias ia_ na configuração recebida.

1. Pare a interface e o serviço central pelo procedimento habitual. Faça backup consistente dos bancos locais e commit do código atual.
2. Extraia o pacote em uma pasta separada. Na raiz do projeto execute `powershell -ExecutionPolicy Bypass -File CAMINHO_DO_PACOTE\install.ps1`. O instalador verifica hashes dos arquivos existentes e recusa versões divergentes.
3. Execute `python -m compileall -q central_service services ui` e reinicie normalmente.
4. Em Gerenciamento de aquisição, abra Importação histórica. Selecione SIG01 e uma hora anterior ao início de toda aquisição CDC (inclusive RAW pendente e arquivos históricos), por exemplo 20/11/2026 08:00–09:00, após confirmar que não há histórico local nesse intervalo. Confirme backup e baixa carga. Clique iniciar e consulte progresso manualmente.
5. Verifique SQL Server (CPU, I/O, bloqueios), logs CDC e checkpoints. A consulta é uma única varredura potencialmente completa, MAXDOP 1, LOCK_TIMEOUT 3s e timeout ODBC existente de 30s. Não use NOLOCK. Se timeout, não aumente automaticamente nem repita em sequência.
6. Compare contagem e timestamps com origem e sinais no Explorador. A publicação é transacional, somente em process_samples; LSNs e operação ficam NULL, event_key HISTORICAL. Parquet e JSON de progresso ficam em data/historical_pilot. Não apague esses arquivos durante o piloto. Não execute arquivamento/expurgo durante homologação.
7. Repetição do mesmo período deve ser recusada pela fronteira temporal. Timestamps duplicados/nulos impedem publicação. Não há preenchimento de lacunas internas nem deduplicação geral com CDC. O operador deve garantir ausência de sobreposição com RAW pendente e arquivos históricos. Apenas sinais já presentes no catálogo analítico são importados. Não recalcula estudos persistidos.
8. Cancelamento cooperativo entre lotes; consulta SQL bloqueada pode aguardar timeout. Não há pausa/retomada automática: falha antes da publicação exige nova solicitação e nova varredura. Se serviço cair após commit e antes do status, conferir dados antes de repetir. Limite 1 hora e 10000 linhas, um job global. Não habilitar acesso remoto à API; usa o modelo local existente sem autenticação adicional.
9. Catálogo exclui metadados físicos com _Quality, preserva derivados e inventário CDC. Não remove dados antigos.

Validação feita: compilação Python. Não testado com SQL Server, DuckDB ou Streamlit neste ambiente. Não é versão de produção para 30 dias. Próxima fase: medir custo de uma varredura, validar identidade e retenção, implementar retomada e publicação de grandes períodos com controle de concorrência.
