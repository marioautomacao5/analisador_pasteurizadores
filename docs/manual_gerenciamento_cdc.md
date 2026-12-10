Manual de operação — Gerenciamento de aquisição CDC

Projeto: Industrial Analytics — Analisador de Pasteurizadores

Versão: Gerenciamento dinâmico de sinais e instâncias CDC

Data: 10/12/2026

Equipamentos: PET, SIG01, SIG02 e SIG03

Status: Migração piloto executada, homologação analítica pendente.

1\. Resultado da implantação

Os últimos resultados confirmam que a transferência do checkpoint do PET foi realizada e que a aquisição avançou utilizando a nova instância CDC.

Eventos RAW armazenados4.341.288





Eventos RAW do PET1.312.256





Redução de colunas CDC do PET49,75%





Equipamentos com checkpoint atualizado4/4







Distribuição dos eventos RAW

PET



1.312.256







SIG01



1.211.283







SIG02



1.211.247







SIG03



606.502









Validação dos checkpoints

Instância PET	Última atualização

dbo\_PZ\_PET	11:37:14

ia\_PET\_7d57c2bfe3	11:41:02



O LSN da nova instância avançou além do último LSN registrado na antiga. Isso confirma o progresso do coletor após a migração.



Pendência: o endpoint /api/v3/status ainda não retornou. Portanto, podemos realizar o commit desta etapa funcional, mas não devemos classificá-la como integralmente homologada nem remover a instância antiga neste momento.



2\. Objetivo da funcionalidade

A ferramenta de Gerenciamento de aquisição permite administrar os sinais capturados pelo SQL Server CDC diretamente pela interface da aplicação, reduzindo a necessidade de intervenções manuais no SSMS.



Suas principais finalidades são:

\- Identificar novos sinais adicionados pelo supervisório.

\- Identificar sinais ainda não capturados pelo CDC.

\- Excluir colunas contendo \_Quality da captura na origem.

\- Criar instâncias CDC otimizadas.

\- Transferir a aquisição entre instâncias mediante validação de LSN.

\- Preservar os dados históricos já armazenados.

\- Remover instâncias CDC obsoletas após homologação.

\- Restringir operações administrativas a usuários autorizados.

A funcionalidade não altera a estrutura das tabelas utilizadas pelo Elipse E3.

3\. Arquitetura de funcionamento

Arquitetura ilustrada com os números reais da migração PET.

A otimização acontece antes da transmissão dos dados ao serviço central. Assim, as informações Quality deixam de ser armazenadas na nova tabela de mudanças do CDC, em vez de serem simplesmente descartadas pelo Python.



4\. Acesso e autenticação

Na interface Streamlit, acesse a página Gerenciamento de aquisição e selecione o equipamento desejado.

Gerenciamento de aquisição



Representação ilustrativa da interfaceEquipamento selecionadoPET







Instância ativaia\_PET\_7d57c2bfe3



Sinais elegíveis



102



Quality capturadas



0







Autenticação administrativa

Usuário SQL Serverusr\_admin\_cdc



Senha••••••••••••



&#x20;Sessão administrativa: 5 minutos de inatividade.

Regras de segurança

Recurso	Configuração

Usuário administrativo	usr\_admin\_cdc

Permissão nos bancos envolvidos	db\_owner

Permissão global sysadmin	Não

Expiração da sessão	300 segundos

Renovação por atualização de tela	Não

Armazenamento permanente de senha	Não previsto

Uso do usuário sa	Desnecessário



A senha administrativa não deve ser adicionada ao .env.central, ao código-fonte ou ao Git.



A configuração atual SCHEMA\_TRUST\_SERVER\_CERTIFICATE=yes permite a conexão TLS sem validar a identidade do servidor pelo certificado. Recomenda-se posteriormente instalar um certificado confiável e eliminar essa exceção.



5\. Inventário de sinais

O inventário compara as colunas existentes na tabela original com as colunas capturadas pelas instâncias CDC.

Sinal	Elegível	Capturado na nova instância

E3TimeStamp	Sim	Sim

CT	Sim	Sim

CT\_Quality	Não	Não

FT01	Sim	Sim

FT01\_Quality	Não	Não

TT06	Sim	Sim

TT06\_Quality	Não	Não

STEP\_NO\_UHT	Sim	Sim

ADM\_PROD\_ENCHEDORA	Sim	Sim



A regra de elegibilidade desconsidera maiúsculas e minúsculas. Qualquer coluna contendo \_Quality é excluída da nova captura.

Interpretação das situações

Elegível	Capturado	Significado

Sim	Sim	Sinal disponível

Sim	Não	Novo sinal pendente de inclusão

Não	Sim	Quality ainda capturada na instância antiga

Não	Não	Exclusão funcionando corretamente





6\. Procedimento operacional de migração

Este procedimento deve ser utilizado tanto para eliminar colunas Quality quanto para incluir novos sinais na aquisição.



Etapa A — Criar instância otimizada

Selecione o equipamento, revise o inventário, autentique-se e marque a confirmação de backup e janela de manutenção.



Clique em Criar instância otimizada.



A aplicação cria uma segunda instância CDC com os sinais elegíveis existentes naquele momento. A aquisição permanece inicialmente na instância anterior.



O SQL Server permite até duas instâncias de captura por tabela. Caso ambas as posições estejam ocupadas, será necessário avaliar as instâncias existentes antes de prosseguir.

Etapa B — Trocar aquisição

Selecione a instância recém-criada em Outra instância e clique em Trocar aquisição, após as verificações de integridade.



A rotina foi projetada para concluir a leitura da instância anterior, verificar a compatibilidade dos limites LSN, estabelecer o checkpoint da nova instância e atualizar a configuração da aquisição.



Não é necessário interromper o supervisório para executar o procedimento, embora seja recomendável utilizar uma janela de menor criticidade operacional.

Etapa C — Remover instância anterior

Esta operação deve ser realizada somente após a homologação da nova aquisição.



A remoção elimina a tabela de mudanças CDC da instância anterior no SQL Server. Os registros já armazenados no DuckDB não devem ser excluídos por essa operação.



Atenção: remover uma instância CDC não é uma operação reversível por simples troca de configuração. Não execute enquanto houver dúvidas sobre lacunas, duplicidades ou eventos pendentes.



7\. Inclusão de novos sinais no futuro

Exemplo: inclusão de um novo sinal de condutividade, pressão, válvula ou comunicação com a envasadora.



Não será necessário desenvolver um novo coletor para cada sinal adicionado, desde que seu tipo de dado seja suportado pelas camadas de aquisição e processamento.

Componente	Necessidade de intervenção

CLP	Conforme origem do sinal

Elipse E3	Configurar registro histórico

SQL Server	Disponibilizar coluna

CDC	Atualizar pela interface

Coletor Python	Não prevista para tipos suportados

DuckDB RAW	Recepção dinâmica

DuckDB analítico	Materialização e validação do sinal

Explorador de sinais	Validar disponibilidade



O histórico de um novo sinal começa quando ele passa a ser efetivamente adquirido. A funcionalidade não recupera automaticamente valores históricos anteriores à sua inclusão.

