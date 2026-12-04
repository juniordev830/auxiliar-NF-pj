# Edição e histórico PJ

PUT /api/pj/lancamentos/{id} recebe o mesmo JSON de criação. DELETE aplica exclusão lógica; lançamentos excluídos não aparecem nas consultas, totais ou exportações. GET /api/pj/lancamentos/{id}/historico aceita page e limit e retorna snapshots JSON antes/depois, ação e data UTC. O token leitor tem acesso ao histórico, assim como aos dados financeiros. O histórico começa após a atualização; não reconstrói ações antigas. O token compartilhado não identifica pessoas. A migração cria novas colunas e tabela de histórico; faça backup antes de atualizar. Não execute rollback da migração com dados reais sem plano de recuperação.

Consulte o [guia do painel de histórico](PAINEL_HISTORICO.md) para navegar pelas alterações com uma credencial de leitura.

## Controle de versão de lançamentos

Consulte `GET /api/pj/lancamentos/{id}` para ler o lançamento ativo e o número de
`versao`. Envie essa versão no JSON da edição ou do pagamento, ou em
`DELETE /api/pj/lancamentos/{id}?versao=N`. Se o número já mudou, a API devolve
`409 Conflict` e não grava a alteração nem seu histórico. Recarregue o
lançamento e revise a mudança antes de tentar novamente.

O campo é opcional para manter clientes anteriores; sem ele, uma requisição
não verifica se o cliente editou a partir de uma consulta antiga. O painel
envia a versão na edição e no pagamento. Criar ou duplicar não usa a versão
de outro lançamento.

## Credenciais individuais

Para cada pessoa, gere um segredo aleatório de pelo menos 32 bytes, codifique-o em Base64 URL e monte o token como `identificador.segredo`. Use um identificador pseudônimo de até 64 caracteres ASCII, com letras, números, hífens ou sublinhados. Calcule o SHA-256 hexadecimal do token inteiro. Configure o hash, o papel e a validade em UTC no ambiente do servidor. Exemplo de nomes das variáveis para o identificador `operador-01`

- `GASTOS_CREDENCIAIS__operador-01__TokenHash`
- `GASTOS_CREDENCIAIS__operador-01__Role` com valor `admin` ou `read`
- `GASTOS_CREDENCIAIS__operador-01__ExpiresAt` no formato `AAAA-MM-DDTHH:mm:ssZ`

Envie o token completo como Bearer. O papel `read` permite consultas, e `admin` também permite alterações. A presença de credenciais individuais desativa os tokens compartilhados. Em implantações que exigem autenticação individual, configure `GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS=true` para impedir que uma configuração vazia volte ao modo de tokens compartilhados. O cliente pode revogar sua credencial com `POST /api/session/logout`. Para revogar administrativamente, retire a entrada correspondente da configuração e reinicie o serviço. Para rotacionar, gere outro segredo com o mesmo identificador. O histórico dos lançamentos PJ inclui `responsavel` para alterações feitas com credenciais individuais.

### Revogações fora do backup financeiro

Configure `GASTOS_CREDENTIAL_REVOCATIONS_DB` com um caminho absoluto em um volume privado e persistente, separado dos bancos financeiros. O serviço importa revogações preexistentes no início e registra as novas nesse arquivo e no banco PJ. Ao restaurar dados financeiros, mantenha o mesmo arquivo de revogações ativo. Se o arquivo for perdido, preservado apenas em uma cópia antiga ou substituído durante a recuperação, rotacione as credenciais antes de reabrir o serviço.
