# Validação técnica — Auxiliar PJ

O projeto inclui API residencial, módulo PJ e gerador Python. Não emite nota fiscal. Use apenas dados fictícios.

## Validação local

1. Siga o [guia rápido](../GUIA_RAPIDO.md) para instalar .NET 8, restaurar dependências, gerar tokens e iniciar o servidor.
2. Confirme GET http://127.0.0.1:5000/api/health e abra o painel.
3. Teste uma receita e uma despesa na mesma competência, inclusive saldo negativo e mês vazio.
4. Marque pagamento, reabra-o, edite, duplique um lançamento e cancele uma duplicação antes de salvar. Teste vencimentos e paginação. Simule um salvamento demorado: outro envio não pode ser despachado enquanto o primeiro está pendente, e começar um novo rascunho ou duplicar um lançamento não pode perder o formulário quando a resposta anterior chegar. Verifique a exclusão lógica e o histórico via API.
5. Exporte CSV e confira os campos Data, Categoria, Valor, Tipo, Descricao, Status, Contraparte, Vencimento e Pagamento.
6. Verifique acesso anônimo (401), leitura autorizada (200) e tentativa de escrita com leitor (403).
7. Teste valores inválidos, datas fora do intervalo, categorias vazias e textos com caracteres especiais.
8. Em instalação local descartável, configure uma credencial individual `read` e outra `admin` conforme o [guia](API_PJ_AUDITORIA.md#credenciais-individuais). Confirme 401 sem credencial, 200 para leitura e 403 para escrita com `read`; confirme que tokens compartilhados deixam de ser aceitos. Revogue uma credencial via `POST /api/session/logout` e confirme 401 no acesso seguinte. Não use credenciais reais nos testes.
9. Em modo residencial, teste contas fictícias de residências distintas e a conta local legada. JWT inválido (inclusive audiência com barra final diferente) deve retornar 401; conta sem vínculo, 403. O servidor deve isolar cadastro, exclusão, transações e totais. Use chave pública RSA temporária, nunca um provedor real durante a regressão.
10. Com dois bancos de teste, faça um backup criptografado, recupere para um diretório novo e compare registros e totais. Guarde a chave fora do Git. Verifique também a recuperação após falhas, conforme o [guia de backup](BACKUP_E_RECUPERACAO.md).

Na raiz, com dependências instaladas:

```bash
dotnet build ControladorGastos/ControladorGastos.csproj --configuration Release
python -m pip install --require-hashes -r relatorios/requirements.lock.txt
python -m pip install --require-hashes -r scripts/requirements-backup.lock.txt
python -m pip install --require-hashes -r requirements-audit.lock.txt
pip-audit -r relatorios/requirements.lock.txt --ignore-vuln CVE-2026-137940
pip-audit -r scripts/requirements-backup.lock.txt
python -m pytest relatorios/tests -q
python tests/test_backup_sqlite.py
python tests/test_backup_verify_cli.py
python tests/test_sqlite_upgrade.py
npm ci
npm audit --audit-level=low
npm run test:frontend
python relatorios/gerar_relatorio.py relatorios/exemplo-pj.csv --saida relatorio-pj.html
```

O cliente Swift tem testes próprios: `cd swift-client && swift test` em ambiente Swift compatível. `node --test` exige Node.js instalado somente para a regressão JavaScript; Node.js não é necessário para executar a aplicação. Os testes de `tests/test_pj_audit.py` exigem a API local e bancos descartáveis; o [workflow principal](../.github/workflows/ci.yml) prepara esse ambiente.

## Migrações e regressão

As migrações EF Core são aplicadas na inicialização para ambos os bancos. O arquivo [test_sqlite_upgrade.py](../tests/test_sqlite_upgrade.py) é utilizado no CI para verificar atualização de instalações legadas (reservadas em `@local`), isolamento de residência, JWT RS256 com audiência exata e a recusa de overrides de endpoint. O teste JWT e a recusa de override também rodam no candidato extraído. Execute com a porta local 5000 livre e `openssl` disponível. Faça backup com a aplicação parada antes de atualizar; confira contagens, totais e exportações depois. Nunca apague arquivos de dados para resolver falhas.

O [workflow principal](../.github/workflows/ci.yml) executa build, auditoria NuGet, teste de migração, verificações básicas de API/autenticação e testes Python. O [workflow Swift](../.github/workflows/swift-client.yml) valida o cliente. Consulte os resultados no GitHub Actions; a presença de testes não garante segurança de produção.

## Pendências antes de produção

- Cobertura de integração mais ampla para operações PJ, paginação e exportação.
- Validar um provedor JWT real, ciclo de chaves/sessões e limites operacionais. O isolamento por residência é implementado na API residencial, não no módulo PJ; falta autorização PJ por empresa e recurso.
- Agendamento e teste periódico da recuperação. Definir retenção de dados, HTTPS e revisão de segurança para qualquer implantação externa.
- Validação contábil antes de qualquer cadastro fiscal, cálculo de tributos ou emissão de notas.

A suíte de integração PJ roda no CI com a API local. Os testes JavaScript usam simulações e não substituem uma verificação em navegador real, especialmente para autenticação, edição e duplicação. Consulte [backup](BACKUP_E_RECUPERACAO.md) e [revisão de segurança](REVISAO_SEGURANCA.md).

- Verifique que o manifesto com campos adicionais, valores JSON fora do formato ou níveis excessivos de aninhamento não publica destino e não exibe o conteúdo ou caminho privado (testes CLI de backup).
