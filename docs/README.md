# Documentação do Auxiliar PJ

Este diretório reúne a documentação técnica e operacional do projeto. Use esta
página como índice: ela explica para que serve cada guia, recomenda uma ordem de
leitura e mostra como acompanhar as funcionalidades sem confundir o módulo
financeiro PJ com o módulo residencial legado.

> **Importante:** o Auxiliar PJ é um protótipo local. Use dados fictícios. A
> aplicação não emite notas fiscais, não calcula tributos, não integra bancos e
> não está pronta para ser publicada na internet ou usada em produção.

## Por onde começar

Escolha o percurso que corresponde à sua necessidade:

| Você quer... | Leia nesta ordem |
| --- | --- |
| Executar a aplicação pela primeira vez | [Guia rápido](../GUIA_RAPIDO.md) → [Painel financeiro](PAINEL_FINANCEIRO.md) |
| Entender as rotas e regras da API | [Documentação técnica](../DOCUMENTACAO.md) → [Auditoria PJ](API_PJ_AUDITORIA.md) |
| Consultar o fluxo de caixa realizado | [Painel financeiro](PAINEL_FINANCEIRO.md) → [Contrato do fluxo de caixa](FLUXO_CAIXA.md) |
| Consultar contas vencidas ou próximas do vencimento | [Contas a vencer](CONTAS_A_VENCER.md) |
| Consultar alterações de um lançamento | [Painel de histórico](PAINEL_HISTORICO.md) → [Auditoria PJ](API_PJ_AUDITORIA.md) |
| Atualizar o programa com segurança | [Banco de dados](BANCO_DE_DADOS.md) → [Backup e recuperação](BACKUP_E_RECUPERACAO.md) |
| Testar uma instalação ou alteração | [Guia de validação](GUIA_DE_VALIDACAO.md) |
| Estudar a estrutura e o código | [Engenharia reversa](ENGENHARIA_REVERSA.md) |
| Entender os limites de segurança | [Revisão de segurança](REVISAO_SEGURANCA.md) |

Para uma visão geral do produto e instruções de instalação, consulte também o
[README principal](../README.md).

## Mapa dos documentos

### Uso da aplicação

#### [Painel financeiro](PAINEL_FINANCEIRO.md)

Explica como abrir o painel de fluxo de caixa em `/financeiro.html`, informar
uma credencial de leitura, escolher o mês do pagamento e definir a data de
referência para as contas em aberto.

O painel apresenta duas leituras diferentes:

- **Movimentação do mês:** receitas recebidas e despesas pagas no mês escolhido,
  agrupadas pela data efetiva do pagamento.
- **Compromissos em aberto:** lançamentos ainda não pagos, de qualquer
  competência, agrupados por vencimento.

Esses números não representam o saldo de uma conta bancária. Não há saldo
inicial, conciliação ou importação de extrato.

#### [Painel de histórico](PAINEL_HISTORICO.md)

Mostra como abrir o histórico a partir de um lançamento ou consultar um ID
diretamente. Cada evento pode apresentar ação, horário UTC, responsável e
diferenças entre os dados anteriores e posteriores.

O histórico é criado a partir da migração de auditoria; ele não recupera
alterações feitas antes dela e não é um registro contábil imutável. O token fica
apenas na memória do navegador. O ID pode estar na URL; o token não.

#### [Contas a vencer](CONTAS_A_VENCER.md)

Documenta `GET /api/pj/contas-a-vencer`. A consulta exige uma data de referência
explícita e reúne todos os lançamentos ativos sem pagamento, sem limitar por
competência. O guia explica as faixas de atraso, vencimento no dia, próximos
sete dias, até trinta dias, mais de trinta dias e sem vencimento.

O resultado inclui quantidades, valores a receber e a pagar e saldo previsto
por faixa. São compromissos registrados, não dinheiro garantido nem saldo
bancário.

#### [Fluxo de caixa realizado](FLUXO_CAIXA.md)

Documenta `GET /api/pj/fluxo-caixa`. Diferentemente do resumo por competência,
esta rota considera a data de pagamento e inclui apenas lançamentos pagos
dentro do mês pedido. Mostra totais mensais e diários e não inclui lançamentos
em aberto.

### API e dados

#### [Auditoria PJ](API_PJ_AUDITORIA.md)

Descreve edição, exclusão lógica, histórico, concorrência otimista e
credenciais individuais.

- Para evitar sobrescrever uma alteração recente, clientes podem enviar o
  número `versao` que leram. Uma versão desatualizada resulta em `409 Conflict`;
  o cliente deve recarregar e revisar antes de tentar novamente.
- A exclusão é lógica: o lançamento deixa de aparecer nas consultas e totais,
  mas a ação permanece no histórico.
- Credenciais individuais usam identificador, segredo, hash, papel e validade.
  `read` permite consultas; `admin` permite também alterações.
- Quando credenciais individuais estão configuradas, tokens compartilhados
  deixam de ser aceitos.
- A revogação externa pode preservar bloqueios ao restaurar um backup antigo.

O guia explica quais configurações são necessárias, o formato da validade e
como revogar ou rotacionar credenciais. Não coloque tokens, hashes operacionais
ou chaves nos arquivos versionados.

#### [Persistência dos módulos](BANCO_DE_DADOS.md)

Explica que o sistema usa dois contextos EF Core e bancos SQLite independentes:

- `ControladorGastosContext` persiste pessoas e transações residenciais.
- `AuxiliarPjContext` persiste lançamentos PJ, histórico e revogações locais.

Cada contexto tem suas próprias migrações. Alterações em entidades precisam ser
refletidas no modelo, na migração e nos testes; não apague um banco para tentar
corrigir uma falha de migração.

O documento também ajuda a investigar divergências entre competência,
vencimento, pagamento e valores apresentados em relatórios.

### Operação e qualidade

#### [Backup e recuperação](BACKUP_E_RECUPERACAO.md)

Apresenta procedimentos de cópia offline, restauração em um diretório novo e
verificação sem manter uma restauração. O servidor deve estar parado durante a
cópia dos bancos, pois os dois arquivos são independentes.

Backups novos exigem criptografia AES-256-GCM. A chave deve ter 32 bytes, ficar
separada do backup e ser protegida. Backups antigos sem criptografia só podem
ser restaurados com uma confirmação explícita, pois seu manifesto SHA-256 não
autentica a origem. Mesmo com criptografia, o diretório temporário da
recuperação contém bancos em claro; proteja o volume e teste o procedimento
antes de depender dele.

Este guia não recomenda substituir os bancos originais. A restauração publica
uma nova cópia e recusa um destino que já exista.

#### [Guia de validação](GUIA_DE_VALIDACAO.md)

Reúne comandos automatizados e verificações manuais. Abrange build .NET, testes
JavaScript/TypeScript, testes Python, migração de SQLite, backup e, quando
disponível, cliente Swift.

Os testes de integração da API precisam de servidor e bancos descartáveis. A
suíte do gerador de relatórios precisa das dependências listadas em
`relatorios/requirements.txt`; testes de backups criptografados usam
`scripts/requirements-backup.txt`.

Uma suíte aprovada é evidência de regressão coberta, não certificação de
segurança ou prontidão para produção.

#### [Revisão de segurança](REVISAO_SEGURANCA.md)

Resume controles existentes e riscos remanescentes, como ausência de HTTPS,
MFA, autorização por empresa e testes completos em navegador. O documento
também explica os limites dos tokens compartilhados, do histórico e dos
backups.

Trate-o como orientação de risco do protótipo, não como auditoria independente
ou garantia de que não existam vulnerabilidades.

### Estudo do código

#### [Engenharia reversa e estudo](ENGENHARIA_REVERSA.md)

Oferece um mapa das pastas, arquivos e símbolos principais, além de um roteiro
para acompanhar dados desde a interface ou API até a persistência e os testes.
É útil para entender uma regra antes de modificá-la e localizar o teste que
protege o comportamento.

## Conceitos que não devem ser confundidos

### Competência, vencimento e pagamento

- **Competência** organiza o lançamento no resumo mensal do módulo PJ.
- **Vencimento** define quando um compromisso deve ser pago ou recebido e é
  usado para classificar atrasos e faixas de vencimento.
- **Data de pagamento** registra quando o dinheiro efetivamente entrou ou
  saiu; é usada no fluxo de caixa realizado.

Um lançamento pode pertencer a uma competência e ser pago em outro mês. Por
isso, o resumo por competência pode ser diferente do fluxo de caixa por data de
pagamento.

### Saldo previsto e saldo realizado

- **Saldo previsto** considera as receitas e despesas lançadas para a
  competência selecionada.
- **Saldo realizado por competência** considera pagamentos preenchidos dentro
  daquela competência.
- **Fluxo de caixa realizado** agrupa pagamentos pelo mês da data de pagamento,
  mesmo quando a competência é anterior.
- **Contas em aberto** considera compromissos não pagos de todas as
  competências.

Nenhum desses indicadores substitui saldo bancário ou conciliação.

### Exclusão e histórico

Excluir um lançamento no módulo PJ é uma exclusão lógica. Ele é removido das
consultas normais, dos resumos e das exportações, mas sua exclusão pode ser
consultada no histórico. Não confunda esse comportamento com apagar registros
diretamente do SQLite.

### Acesso de leitura e administração

Todas as rotas `/api`, exceto `/api/health`, exigem `Authorization: Bearer
<token>`. Uma credencial de leitura permite consultar; a credencial de
administração permite também criar, editar, pagar, reabrir e excluir.

Ausência ou invalidade resulta em `401`; falta de permissão para escrever
resulta em `403`. A aplicação foi concebida para uso local e deve permanecer
restrita a `127.0.0.1`.

## Estrutura do projeto

| Diretório | Conteúdo |
| --- | --- |
| [`ControladorGastos/`](../ControladorGastos/) | API ASP.NET Core, modelos, migrações, painel e arquivos estáticos |
| [`ControladorGastos/PJ/`](../ControladorGastos/PJ/) | Contexto, modelos, endpoints, credenciais e migrações PJ |
| [`ControladorGastos/wwwroot/`](../ControladorGastos/wwwroot/) | HTML, CSS e JavaScript servido pela API |
| [`src/`](../src/) | Fontes TypeScript do frontend |
| [`relatorios/`](../relatorios/) | Gerador de relatório Python e testes |
| [`scripts/`](../scripts/) | Backup, criptografia e utilitários de operação |
| [`swift-client/`](../swift-client/) | Cliente de terminal experimental e testes Swift |
| [`tests/`](../tests/) | Testes de integração, migração, backup e frontend |
| [`.github/workflows/`](../.github/workflows/) | Workflows de build, testes e auditorias |

O TypeScript fica em `src/`; `npm run build:frontend` gera JavaScript em
`ControladorGastos/wwwroot/js/`, que é o conteúdo servido pelo backend. Edite
os fontes TypeScript e execute a compilação para atualizar os arquivos gerados.

## Comandos de referência

Execute os comandos a partir da raiz do repositório.

### Compilar a API

```bash
dotnet build ControladorGastos/ControladorGastos.csproj --configuration Release
```

### Compilar o frontend e rodar os testes JavaScript/TypeScript

```bash
npm ci
npm audit --audit-level=low
npm run test:frontend
```

### Testar relatórios

```bash
python -m pip install --require-hashes -r relatorios/requirements.lock.txt
python -m pip install --require-hashes -r requirements-audit.lock.txt
pip-audit -r relatorios/requirements.lock.txt --ignore-vuln CVE-2026-137940
python -m pytest relatorios/tests -q
```

### Testar cópia de segurança

```bash
python -m pip install --require-hashes -r scripts/requirements-backup.lock.txt
python -m pip install --require-hashes -r requirements-audit.lock.txt
pip-audit -r scripts/requirements-backup.lock.txt
python tests/test_backup_sqlite.py
python tests/test_backup_verify_cli.py
python tests/test_sqlite_upgrade.py
```

### Testar cliente Swift

```bash
cd swift-client
swift test
```

Para comandos da API com banco e servidor de teste, siga as instruções do
[guia de validação](GUIA_DE_VALIDACAO.md). Não execute testes de integração com
dados reais.

## Convenções para manutenção

1. Identifique primeiro qual contexto é responsável pelo dado. PJ e residencial
   usam bancos diferentes.
2. Preserve as regras de validação monetária; valores persistidos e agregados
   devem manter precisão em centavos.
3. Ao mudar o contrato da API, atualize os consumidores, os testes e a
   [documentação técnica](../DOCUMENTACAO.md).
4. Ao mudar uma entidade EF Core, crie uma migração para o contexto correto e
   teste a atualização de banco legado.
5. Não coloque segredos, tokens, backups ou dados financeiros reais no Git.
6. Mantenha conteúdo de usuário como texto; não o interprete como HTML.
7. Preserve a proteção contra fórmulas ao exportar CSV.
8. Faça backup dos dois bancos antes de atualizações locais importantes.
9. Teste uma restauração em destino novo; não presuma que a existência de uma
   cópia significa que ela pode ser recuperada.
10. Mantenha a aplicação acessível apenas pelo loopback enquanto não existir
    uma arquitetura segura de implantação externa.
11. Atualize os arquivos `*.lock.txt` com hashes junto com qualquer mudança
    nas dependências Python; o CI instala em modo `--require-hashes`.
    Para atualizar os locks usando Python 3.11 como destino, regenere-os com
    `uv pip compile --python-version 3.11 --generate-hashes --no-emit-index-url`,
    apontando o arquivo de requisitos de entrada e o destino de lock
    correspondente. Revise o diff e execute os testes e `pip-audit` antes de
    integrar a atualização. A auditoria dos relatórios ignora temporariamente
    CVE-2026-137940, que afeta uma função ImageMath do Pillow sem versão
    corrigida publicada; o gerador consome CSV e não usa essa função. Remova a
    exceção quando houver versão corrigida.

## Glossário

| Termo | Significado neste projeto |
| --- | --- |
| API | Rotas HTTP que recebem e retornam dados da aplicação |
| Competência | Período ao qual um lançamento financeiro pertence |
| Contraparte | Cliente ou fornecedor associado ao lançamento |
| Credencial individual | Token atribuído a um identificador com papel e validade |
| Exclusão lógica | Marcação de remoção sem apagar o registro físico |
| Fluxo realizado | Entradas e saídas agrupadas pela data de pagamento |
| Histórico | Eventos de criação e alteração registrados pelo módulo PJ |
| Lançamento | Registro de receita ou despesa |
| Migração | Alteração versionada da estrutura do banco |
| Papel `admin` | Credencial que pode ler e alterar |
| Papel `read` | Credencial que pode apenas consultar |
| Revogação | Bloqueio de uma credencial anteriormente válida |
| SQLite | Banco de dados em arquivo usado pelos módulos |
| Vencimento | Data limite do compromisso financeiro |
| Versão | Número usado para detectar edição baseada em dado desatualizado |

## Voltar ao início

- [README principal](../README.md)
- [Guia rápido](../GUIA_RAPIDO.md)
- [Documentação técnica](../DOCUMENTACAO.md)
