# Revisão de segurança — integração PJ

## Controles introduzidos

- API restrita ao loopback. O modo padrão exige dois tokens compartilhados distintos; o modo opcional usa credenciais individuais com papel `read` ou `admin` e validade UTC. Leitura e escrita exigem permissão correspondente. Com `GASTOS_REQUIRE_INDIVIDUAL_CREDENTIALS=true`, a aplicação não inicia sem credenciais individuais ou modo JWT configurado. `Kestrel:Endpoints` é recusado antes de abrir os bancos; a atualização dinâmica de endereços de escuta é desativada.
- Credenciais com `Household` e JWT RS256 (modo exclusivamente residencial) usam vínculo definido no servidor e filtros nas pessoas/transações; o legado permanece em `@local`. JWT exige assinatura, emissor e audiência exatos (inclusive barra final), validade e sujeito configurado.
- Cache-Control no-store nas respostas da API, proteção contra enquadramento, nosniff e política de conteúdo restritiva (scripts locais; estilos inline ainda permitidos).
- Sessão web apenas em memória, limpeza de dados no logout/401 e temporizador local. Respostas de consultas obsoletas são descartadas.
- Histórico PJ transacional, exclusão lógica, concorrência otimista durante operações simultâneas e paginação no SQL.
- Escape de HTML e de campos CSV, centavos inteiros nos totais e diagnóstico de entradas inválidas.
- Backup novo exige AES-256-GCM com autenticação do manifesto e dos bancos. Backups legados sem criptografia só são restaurados mediante opção explícita de compatibilidade; consulte [backup e recuperação](BACKUP_E_RECUPERACAO.md).
- Dependências Python travadas com hashes e verificadas por `pip-audit`; dependências npm usam `package-lock.json`, `npm ci` e `npm audit`.
- Exceção temporária e documentada para CVE-2026-137940 no Pillow: não há versão corrigida publicada no momento, e o gerador de relatórios não processa imagens nem usa `ImageMath`. Remover a exceção quando o upstream publicar correção e atualizar o lock.

## Limitações e riscos remanescentes

- Tokens compartilhados não identificam pessoas, não expiram no servidor e não são revogados ao sair do painel. Credenciais individuais podem expirar e ser revogadas por `POST /api/session/logout`, mas seus papéis `read`/`admin` não isolam registros PJ por empresa ou proprietário. Na API residencial o escopo `Household` é opcional e separa dados pela residência do vínculo. Para manter revogações ao restaurar um backup financeiro antigo, use [armazenamento de revogações separado](API_PJ_AUDITORIA.md#revogações-fora-do-backup-financeiro) ou rotacione credenciais.
- Histórico não é imutável contra acesso direto ao banco, não inclui ações anteriores à migração e contém dados financeiros; precisa de retenção e acesso apropriados. Não representa auditoria contábil formal.
- A concorrência otimista protege alterações simultâneas durante a requisição. O painel também envia a versão do lançamento ao editar ou registrar pagamento; clientes que omitem a versão não têm a mesma proteção contra edição desatualizada. Consulte o [controle de versão PJ](API_PJ_AUDITORIA.md#controle-de-versão-de-lançamentos).
- Backups não são agendados. Backups legados sem criptografia usam hashes que não autenticam manifesto e conteúdo; não os trate como confiáveis sem validação independente. Para novas cópias, a criptografia é obrigatória. Proteja a chave fora do Git e teste a recuperação; o destino temporário contém dados em claro. Pare a aplicação antes de copiar os dois bancos.
- Ainda não há suíte E2E de navegador real no CI, análise dinâmica de segurança abrangente, teste de carga, MFA ou HTTPS. O modo JWT precisa de validação com o provedor de identidade real e rotação/encerramento de sessão; a regressão local usa apenas chave RSA de teste. Credenciais individuais são opcionais e não substituem autorização PJ por recurso. Não publique na internet nem use dados financeiros reais.
- A política CSP atual restringe scripts à mesma origem e permite estilos inline. Ao alterar o painel, confira seus recursos em navegador real e mantenha os testes de cabeçalhos; não assuma que uma política mais restritiva funcionará sem adaptação.

## Validação

CI: build e auditoria NuGet, npm e Python; autenticação por tokens compartilhados/individuais e JWT de teste, migração SQLite, isolamento residencial, ciclo PJ, testes Python/Swift e regressões JS/backup em workflows separados. O CI verifica revogação e recuperação com dados fictícios; repete a regressão JWT no pacote extraído. Revise os resultados no GitHub Actions antes de integrar alterações à `main`. Esta revisão não certifica ausência de vulnerabilidades.
