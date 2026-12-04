# Revisão de segurança — integração PJ

## Controles introduzidos

- API restrita ao loopback. O modo padrão exige dois tokens compartilhados distintos; o modo opcional usa credenciais individuais com papel `read` ou `admin` e validade UTC. Leitura e escrita exigem permissão correspondente. Com `GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS=true`, a aplicação não inicia sem credenciais individuais.
- Cache-Control no-store nas respostas da API, proteção contra enquadramento, nosniff e política de conteúdo restritiva (scripts locais; estilos inline ainda permitidos).
- Sessão web apenas em memória, limpeza de dados no logout/401 e temporizador local. Respostas de consultas obsoletas são descartadas.
- Histórico PJ transacional, exclusão lógica, concorrência otimista durante operações simultâneas e paginação no SQL.
- Escape de HTML e de campos CSV, centavos inteiros nos totais e diagnóstico de entradas inválidas.
- Backup manual em diretório novo, verificação de integridade SQLite e hashes; restauração não substitui os originais. Há modo opcional criptografado com AES-256-GCM; consulte [backup e recuperação](BACKUP_E_RECUPERACAO.md).

## Limitações e riscos remanescentes

- Tokens compartilhados não identificam pessoas, não expiram no servidor e não são revogados ao sair do painel. Credenciais individuais podem expirar e ser revogadas por `POST /api/session/logout`, mas seus papéis `read`/`admin` não isolam registros por empresa, residência ou proprietário. Para manter revogações ao restaurar um backup financeiro antigo, use [armazenamento de revogações separado](API_PJ_AUDITORIA.md#revogações-fora-do-backup-financeiro) ou rotacione credenciais.
- Histórico não é imutável contra acesso direto ao banco, não inclui ações anteriores à migração e contém dados financeiros; precisa de retenção e acesso apropriados. Não representa auditoria contábil formal.
- A concorrência otimista protege alterações simultâneas durante a requisição. O painel também envia a versão do lançamento ao editar ou registrar pagamento; clientes que omitem a versão não têm a mesma proteção contra edição desatualizada. Consulte o [controle de versão PJ](API_PJ_AUDITORIA.md#controle-de-versão-de-lançamentos).
- Backups não são agendados. Sem a opção de criptografia, os bancos ficam em claro, e o hash não autentica um manifesto alterado junto com os dados. Com AES-256-GCM, proteja a chave fora do Git e teste a recuperação; o destino temporário contém dados em claro. Pare a aplicação antes de copiar os dois bancos.
- Ainda não há teste E2E em navegador real, análise dinâmica de segurança, teste de carga, MFA ou HTTPS. Credenciais individuais são opcionais e não substituem autorização por recurso. Não publique na internet nem use dados financeiros reais.
- A política CSP atual restringe scripts à mesma origem e permite estilos inline. Ao alterar o painel, confira seus recursos em navegador real e mantenha os testes de cabeçalhos; não assuma que uma política mais restritiva funcionará sem adaptação.

## Validação

CI: build e auditoria NuGet, autenticação por tokens compartilhados, migração SQLite, ciclo PJ, testes Python/Swift e regressões JS/backup em workflows separados. Teste também as credenciais individuais, a revogação e a recuperação com dados fictícios em ambiente local. Revise os resultados no GitHub Actions antes de integrar alterações à `main`. Esta revisão não certifica ausência de vulnerabilidades.
