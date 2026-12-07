# Pasteurização Analytics — atualização Storage 1.0
Base: d034c481c4b3d252e66207cefaf26c6aa2b61be0.

## Instalação Windows
Pare Streamlit e serviço central com Ctrl+C. Não pare CDC SQL Server. Preserve `.env.central`, `sources.json` local, `data`, logs e `.venv-1`. Faça backup consistente dos bancos e código em armazenamento independente. Extraia o ZIP sobre a raiz existente (não substitua sources.json se houver configuração local diferente). Não execute app.py legado.

```powershell
python -m pip install -r requirements-final.txt
python -m unittest discover -s tests -p test_storage.py -v
python -m unittest discover -s tests -p test_final.py -v
python -m central_service
```
Em outro terminal, mesmo ambiente:
```powershell
python -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
```
Abra Armazenamento. Confira `/health`, `/api/v1/status`, `/api/v3/status`, `/api/storage/status`. Compare checkpoints e pendências com valores anteriores. Não habilite manutenção se houver regressão.

## Configuração
Acrescente storage.env.example ao .env.central sem duplicar chaves. Defaults seguros: monitoramento ativo, arquivamento agendado e exclusão desligados. RAM disponível mínima 3 GiB, CPU instantânea 75%, reserva de 20 GiB mais 0,5 GiB para manutenção. Esses controles não são limites absolutos de memória/disco e não interrompem aquisição. CSV em logs/storage_resources.csv a cada minuto. Diagnóstico completo pode consumir recursos; execute em baixa carga. Testes Parquet geram arquivos em benchmark, que podem ser removidos manualmente após análise. Lotes de 1000, máximo 10000, um equipamento por minuto no agendamento RAW. Sem exclusão automática agendada.

## Arquivamento e retenção
RAW: idade por received_at, checkpoint da instância e marcador de processamento para operações 2/4. Operações 1/3 não exigem marcador. Analytics: idade por sample_timestamp, inválidos preservados. Arquivos diários por equipamento, ZSTD, SHA256, comparação bidirecional EXCEPT ALL, catálogo e chaves no RAW. Falha entre publicação e commit pode deixar arquivo órfão; não apagar sem auditoria. Catálogo usa caminhos relativos ao diretório de arquivo. Não altere arquivos publicados. O catálogo de chaves cresce e deverá ser dimensionado.

Para teste manual use a página ou POST /api/storage/archive/raw/PET?benchmark=true. Para arquivar elegíveis sem apagar: POST /api/storage/archive/raw/PET. Habilite CENTRAL_ENABLE_ARCHIVING=true somente após testes de carga. Para purga RAW manual, copie o arquivo para volume independente mantendo caminho relativo, configure CENTRAL_BACKUP_PATH, CENTRAL_ENABLE_AUTO_PURGE=true e reinicie. POST /api/storage/purge/{id} revalida checksum, conteúdo, checkpoint e processamento antes de excluir. A configuração permite purga manual, não agenda exclusão. POST /api/storage/restore/{id} reinsere RAW sem alterar checkpoints. Preserve analytics_processed; recuperação não força reprocessamento. Teste em cópia antes de usar purga em produção. Não exponha API sem autenticação em rede.

## Limitações desta entrega
Retenção analítica destrutiva, consulta histórica transparente, expiração RAW 365 dias, compactação automática e backup integral automatizado NÃO implementados. Analytics permanece integral no DuckDB. RAW arquivado pode ser lido diretamente em DuckDB separado via read_parquet. Exclusão RAW não garante redução física imediata; blocos podem ser reutilizados. Não execute VACUUM/compactação sem backup e teste offline. Indicadores v1/v3 passam a refletir RAW ativo após purga. Não há garantia de capacidade anual nem de latência sob carga. Testes Windows/SQL Server devem ser executados no ambiente real.

## Migração para PC industrial
Pare ambos os processos, copie código, .env.central, sources.json, bancos completos e arquivos Parquet (incluindo catálogo RAW). Preserve caminhos relativos. Instale Python/ODBC e dependências. Configure CENTRAL_DUCKDB_PATH, CENTRAL_ANALYTICS_PATH e CENTRAL_ARCHIVE_PATH para volumes dedicados. Perfil production é identificador; ajuste explicitamente limites e lotes. Verifique conectividade SQL, permissões, checkpoints, arquivos e hashes. Inicie apenas uma instância central. Não reinicialize checkpoints. Configure backup independente antes de autorizar exclusão. Rollback: pare serviço, restaure código anterior; se houve purga, restaure os lotes antes de voltar ou use backup consistente com atenção à janela CDC.
