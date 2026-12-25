# Persistência dos módulos PJ e residencial

[Program.cs](../ControladorGastos/Program.cs) registra dois contextos Entity Framework Core com SQLite. A separação preserva os dados do controle residencial durante mudanças no módulo financeiro PJ. Cada contexto tem suas próprias migrações.

| Contexto | Entidades | Regras para manutenção |
| --- | --- | --- |
| [ControladorGastosContext](../ControladorGastos/Data/ControladorGastosContext.cs) | `Pessoa`, `Transacao` | Use a [série de migrações residenciais](../ControladorGastos/Data/Migrations) em alterações do modelo residencial. |
| [AuxiliarPjContext](../ControladorGastos/PJ/AuxiliarPjContext.cs) | `LancamentoPj`, `LancamentoHistorico`, `RevokedCredential` | Valor configurado como decimal com precisão 14 e escala 2. Competência indexada, exclusão lógica pelo campo `ExcluidoEm` e concorrência otimista via `Versao`. |

A migração `EscopoResidencial` acrescenta `Pessoa.Residencia` e o índice correspondente. Registros existentes ficam em `@local`. O contexto residencial filtra `Pessoa` e `Transacao` pela residência server-side da requisição; transações herdam o escopo da pessoa pela chave estrangeira. A migração não move dados antigos para contas novas automaticamente. O banco físico e os backups podem conter várias residências: controle de acesso da API não é criptografia do arquivo.

O [módulo HTTP PJ](../ControladorGastos/PJ/AuxiliarPjEndpoints.cs) aplica as regras de lançamentos e usa o histórico para registrar ações sobre os dados. A tabela de histórico tem índice por `LancamentoId` e campos para ação, responsável, estado anterior e estado posterior. O modelo de revogação tem o digest como chave.

Ao investigar uma divergência num relatório, compare as datas de competência, vencimento e pagamento no modelo. Verifique também se o relatório deve usar o filtro normal que exclui lançamentos removidos ou uma consulta de auditoria.

O [guia de recuperação](BACKUP_E_RECUPERACAO.md) descreve o procedimento para cópias dos bancos. A [documentação de auditoria PJ](API_PJ_AUDITORIA.md) apresenta os contratos de consulta.
