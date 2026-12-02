USE BD_Instrumentos_PZ_PET;
GO

-- Remover a configuração CDC atual
EXEC sys.sp_cdc_disable_db;
GO

-- Criar novamente a infraestrutura CDC
EXEC sys.sp_cdc_enable_db;
GO

-- Confirmar que o CDC está habilitado
SELECT
    name,
    is_cdc_enabled
FROM sys.databases
WHERE name = DB_NAME();
GO

--Cria nova captura após reinicialização
USE BD_Instrumentos_PZ_PET;
GO

EXEC sys.sp_cdc_enable_table
    @source_schema = N'dbo',
    @source_name = N'PZ_PET',
    @role_name = NULL,
    @supports_net_changes = 0;
GO