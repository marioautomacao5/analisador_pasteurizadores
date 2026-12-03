USE BD_Instrumentos_PZ_PET;
GO

--Recria a instância com a estrutura atual da tabela, incluindo ADM_PROD_ENCHEDORA.
--Importante: desabilitar a instância elimina a captura CDC anterior e seus dados de alteração. Execute essa etapa somente depois de confirmar que não precisa recuperar eventos ainda não coletados.

EXEC sys.sp_cdc_disable_table
    @source_schema = N'dbo',
    @source_name = N'PZ_PET',
    @capture_instance = N'dbo_PZ_PET';
GO

EXEC sys.sp_cdc_enable_table
    @source_schema = N'dbo',
    @source_name = N'PZ_PET',
    @role_name = NULL,
    @capture_instance = N'dbo_PZ_PET',
    @supports_net_changes = 0;
GO

--Confirma nova estrutura CDC
EXEC sys.sp_cdc_get_captured_columns
    @capture_instance = N'dbo_PZ_PET';
GO

--Reinicia o checkpoint do CDC
SELECT
    sys.fn_cdc_get_min_lsn('dbo_PZ_PET') AS min_lsn,
    sys.fn_cdc_get_max_lsn() AS max_lsn;
GO
