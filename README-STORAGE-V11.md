# Storage V1.1 — candidato para homologação

Patch incremental sobre o ZIP fornecido. Pare Streamlit e central com Ctrl+C antes de substituir os arquivos. Preserve data, .env.central, sources.json e .venv-1. Faça backup dos arquivos de código substituídos. Não pare os jobs CDC.

Atualize somente as chaves existentes em .env.central (não duplique nem substitua credenciais):

```dotenv
CENTRAL_BACKUP_PATH=D:/Industrial_Analytics
CENTRAL_BACKUP_ID=e9347724-f813-4a44-b4e2-7703f1802a3c
CENTRAL_BACKUP_MODE=removable
CENTRAL_BACKUP_MAX_SIZE_GB=150
CENTRAL_BACKUP_MIN_FREE_GB=50
CENTRAL_ENABLE_BACKUP=true
CENTRAL_ENABLE_ARCHIVING=false
CENTRAL_ENABLE_AUTO_PURGE=false
CENTRAL_ALLOW_PURGE_BEFORE_BACKUP=false
```

Execute `python -m unittest discover -s tests -p 'test_storage.py' -v` e `python -m unittest discover -s tests -p 'test_backup_v11.py' -v`. Reinicie `python -m central_service` e Streamlit. Aguarde pelo menos 60 segundos. Compare SHA256 do primeiro arquivo no HD e manifesto. O sincronizador copia até 20 arquivos por ciclo, sem sobrescrever arquivos finais. Arquivos .partial interrompidos são preservados; não representam backups concluídos. Não desconecte durante cópia; pare o serviço antes da remoção segura nesta versão candidata. A sincronização ocorre sempre que o destino estiver conectado, não por calendário.

Não habilite purge até homologar a função real de recuperação e a exclusão em banco sintético, além de medir capacidade e obter backup consistente. A política local antes do backup exige CENTRAL_ALLOW_PURGE_BEFORE_BACKUP=true explicitamente. A retenção analítica e expiração de 365 dias não são implementadas. Backup de bancos ativos, catálogo e checkpoints ainda exige procedimento offline consistente; não copie DuckDB ativo. O patch não implementa snapshots mensais automáticos. A migração do destino exige copiar e verificar os arquivos, preservar o marcador e atualizar o caminho; recibos existentes pressupõem que a cópia foi integral. Não reutilize a identidade em dois destinos simultaneamente. O limite é lógico e não reserva espaço. Testes DuckDB devem ser executados na máquina do usuário.
