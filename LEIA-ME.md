# Atualização CDC — piloto para homologação
Pare o serviço central e Streamlit antes de instalar. Extraia fora do projeto e execute `powershell -ExecutionPolicy Bypass -File .\install.ps1 -Project 'C:\caminho\analisador_pasteurizadores'`. Faça backup independente dos bancos e arquivos de dados. Reinicie pelos comandos habituais. Não substitui sources.json na instalação.

A página Gerenciamento de aquisição consulta metadados ao abrir/recarregar. A conta leitora precisa visualizar metadados CDC e tabela fonte. A autenticação SQL exige db_owner no banco ou sysadmin; prefira conta dedicada. O servidor central deve permanecer em loopback e a interface administrativa não deve ser exposta a usuários não confiáveis. Para conexão administrativa, o certificado SQL deve ser confiável; SCHEMA_TRUST_SERVER_CERTIFICATE=yes permite exceção explícita (não recomendado). Credenciais em memória por até 300 segundos de inatividade, sem pooling ODBC; conexões fechadas após cada ação. Ações em andamento podem concluir. Não há contagem regressiva visual nem monitor periódico em segundo plano nesta versão.

## Homologação
1. Em ambiente de teste, confira inventário, timestamp e tipos. Registre contagens, tamanho CDC, atraso e tempo de aquisição. Verifique se há apenas uma instância. Não altere tipos durante migração.
2. Autentique; crie instância otimizada. Verifique no SQL `EXEC sys.sp_cdc_help_change_data_capture` e confirme lista sem _Quality. Aguarde captura avançar. Não remova a antiga.
3. Atualize página, selecione candidata e troque aquisição. O worker fica bloqueado durante drenagem da instância antiga; o novo checkpoint recebe o último LSN completo. A configuração é persistida em sources.json. Valide logs, contagens e amostras antes/depois da fronteira. Teste reinício do serviço.
4. Verifique novo sinal no catálogo após primeira amostra. Valores anteriores ficam nulos. Compare estudos existentes. Alterações de tipos/renomeações exigem revisão manual. Não há backfill automático.
5. Aguarde mais de 5 minutos sem operação e tente ação: deve exigir nova autenticação. Teste logout e senha incorreta. Confira logs sem credenciais.
6. Somente após validar continuidade, selecione a instância anterior e remova. O sistema exige avanço do checkpoint novo, mas isso não substitui conferência humana. Repita para cada equipamento. Durante sobreposição há custo extra CDC. Compare desempenho após retirada.

## Recuperação
Antes da troca, mantenha a antiga ativa e remova candidata apenas via DBA após revisão. Após troca, NÃO restaure sources.json ou checkpoint cegamente: isso pode duplicar eventos. Pare serviço, preserve bancos e configuração, confira fronteira e retenção com DBA. Backup dos arquivos permite reverter código mantendo configuração ativa; não reverte DDL. Não remova instância antiga até homologação.

## Limitações
Piloto: compilação Python realizada; SQL Server/Elipse/Windows e testes de integração não executados neste ambiente. Não há monitor automático, auditoria persistente dedicada, detecção completa de tipos ou rollback automatizado. A filtragem Python é imediata; redução no CDC somente após migração e retirada da antiga. Histórico não é apagado. Não instalar diretamente em produção sem homologação.
