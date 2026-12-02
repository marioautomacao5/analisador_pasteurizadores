USE BD_Instrumentos_PZ_PET;
GO

-- Deve ser usado para criar uma segunda instância do CDC mantendo a primeira ativa para inserir a nova coluna na coleta
SELECT
    capture_instance,
    start_lsn,
    create_date,
    supports_net_changes
FROM cdc.change_tables
WHERE source_object_id = OBJECT_ID('dbo.PZ_PET');
GO