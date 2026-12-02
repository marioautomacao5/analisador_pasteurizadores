USE BD_Instrumentos_PZ_PET;
GO
-- Usar quando um novo sinal for criado no banco de dados
-- Verificar se a coluna existe na tabela de origem
SELECT
    COLUMN_NAME,
    DATA_TYPE,
    IS_NULLABLE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'dbo'
  AND TABLE_NAME = 'PZ_PET'
ORDER BY ORDINAL_POSITION;
GO

-- Verificar as instâncias CDC existentes
EXEC sys.sp_cdc_help_change_data_capture;
GO

-- Verificar as colunas capturadas pela instância atual
EXEC sys.sp_cdc_get_captured_columns
    @capture_instance = N'dbo_PZ_PET';
GO